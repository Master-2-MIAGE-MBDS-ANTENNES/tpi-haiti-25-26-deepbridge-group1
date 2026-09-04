using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class CreateAnalysisUseCaseTests
{
    private readonly Mock<IAnalysisCommandRepository> _analysisCmd   = new();
    private readonly Mock<IPatientQueryRepository>    _patientQuery  = new();
    private readonly Mock<IFileStorageService>        _storage       = new();
    private readonly Mock<IAnalysisQueryRepository>   _analysisQuery = new();
    private readonly Mock<ICurrentUserService>        _currentUser   = new();

    public CreateAnalysisUseCaseTests()
    {
        _currentUser.Setup(u => u.UserId).Returns("doctor-1");
        _currentUser.Setup(u => u.UserName).Returns("dr.dupont");
        _currentUser.Setup(u => u.IsAdmin).Returns(false);

        // Par défaut : aucune analyse existante (pas de doublon)
        _analysisQuery.Setup(r => r.GetByPatientIdAsync(It.IsAny<Guid>(), null, default))
                      .ReturnsAsync([]);
    }

    private CreateAnalysisUseCase Sut() =>
        new(_analysisCmd.Object, _patientQuery.Object, _storage.Object, _analysisQuery.Object, _currentUser.Object, NullLogger<CreateAnalysisUseCase>.Instance);

    private static readonly Guid   ValidPatientId = Guid.NewGuid();
    private const string           ValidDicomPath = "/data/uploads/dicom/patient1/serie1";
    private static Patient         SamplePatient() =>
        Patient.Create("Jean", "Dupont", "CHU-001");

    private CreateAnalysisRequest ValidRequest(string variant = "base") => new(
        PatientId:    ValidPatientId.ToString(),
        DicomPath:    ValidDicomPath,
        ModelVariant: variant);

    private void SetupHappyPath(Patient? patient = null)
    {
        _patientQuery.Setup(r => r.GetByIdAsync(ValidPatientId, default))
                     .ReturnsAsync(patient ?? SamplePatient());
        _storage.Setup(s => s.ExistsAsync(ValidDicomPath, default))
                .ReturnsAsync(true);
    }

    [Fact]
    public async Task ExecuteAsync_ValidRequest_ReturnsAnalysisInPendingStatus()
    {
        SetupHappyPath();

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal("pending",      result.Status);
        Assert.Equal(ValidDicomPath, result.DicomPath);
        Assert.Equal("base",         result.ModelVariant);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_InvalidPatientIdFormat_ReturnsError()
    {
        var req = new CreateAnalysisRequest("not-a-guid", ValidDicomPath);

        var (result, error) = await Sut().ExecuteAsync(req);

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("PatientId", error, StringComparison.OrdinalIgnoreCase);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_InvalidModelVariant_ReturnsError()
    {
        var req = ValidRequest("invalid_variant");

        var (result, error) = await Sut().ExecuteAsync(req);

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("ModelVariant", error, StringComparison.OrdinalIgnoreCase);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_PatientNotFound_ReturnsError()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(ValidPatientId, default))
                     .ReturnsAsync((Patient?)null);

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains(ValidPatientId.ToString(), error);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_DicomPathNotFound_ReturnsError()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(ValidPatientId, default))
                     .ReturnsAsync(SamplePatient());
        _storage.Setup(s => s.ExistsAsync(ValidDicomPath, default))
                .ReturnsAsync(false);

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("introuvable", error, StringComparison.OrdinalIgnoreCase);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_WithFineTuned_SetsCorrectVariant()
    {
        SetupHappyPath();

        var (result, _) = await Sut().ExecuteAsync(ValidRequest("finetuned"));

        Assert.Equal("finetuned", result!.ModelVariant);
    }

    [Fact]
    public async Task ExecuteAsync_CaseInsensitiveModelVariant_Accepted()
    {
        SetupHappyPath();

        var (result, error) = await Sut().ExecuteAsync(ValidRequest("BASE"));

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal("base", result.ModelVariant);
    }

    [Fact]
    public async Task ExecuteAsync_StoresCorrectPatientId()
    {
        SetupHappyPath();
        Analysis? captured = null;
        _analysisCmd.Setup(c => c.AddAsync(It.IsAny<Analysis>(), default))
                    .Callback<Analysis, CancellationToken>((a, _) => captured = a);

        await Sut().ExecuteAsync(ValidRequest());

        Assert.NotNull(captured);
        Assert.Equal(ValidPatientId, captured.PatientId);
        Assert.Equal(AnalysisStatus.Pending, captured.Status);
    }

    [Fact]
    public async Task ExecuteAsync_DuplicatePendingAnalysis_ReturnsExisting()
    {
        SetupHappyPath();
        var existingAnalysis = Analysis.Create(ValidPatientId, ValidDicomPath);
        _analysisQuery.Setup(r => r.GetByPatientIdAsync(ValidPatientId, null, default))
                      .ReturnsAsync([existingAnalysis]);

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal(existingAnalysis.Id.ToString(), result.Id);
        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }
}
