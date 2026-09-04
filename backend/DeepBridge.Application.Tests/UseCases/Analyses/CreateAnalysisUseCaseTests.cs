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

        _analysisQuery.Setup(r => r.GetByPatientIdAsync(It.IsAny<Guid>(), null, default))
                      .ReturnsAsync([]);
    }

    private CreateAnalysisUseCase Sut() =>
        new(_analysisCmd.Object, _patientQuery.Object, _storage.Object, _analysisQuery.Object, _currentUser.Object, NullLogger<CreateAnalysisUseCase>.Instance);

    private static readonly Guid ValidPatientId = Guid.NewGuid();
    private const string         ValidDicomPath = "/data/uploads/dicom/patient1/serie1";

    // createdBy = "doctor-1" pour que l'isolation passe en mode non-admin
    private static Patient SamplePatient(string? createdBy = "doctor-1") =>
        Patient.Create("Jean", "Dupont", "CHU-001", createdBy: createdBy);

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

        var (result, isNew, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.True(isNew);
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

        var (result, _, error) = await Sut().ExecuteAsync(req);

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("PatientId", error, StringComparison.OrdinalIgnoreCase);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_InvalidModelVariant_ReturnsError()
    {
        var req = ValidRequest("invalid_variant");

        var (result, _, error) = await Sut().ExecuteAsync(req);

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

        var (result, _, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains(ValidPatientId.ToString(), error);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_PatientOwnedByOtherDoctor_ReturnsError()
    {
        // Patient créé par doctor-2, connecté en tant que doctor-1
        _patientQuery.Setup(r => r.GetByIdAsync(ValidPatientId, default))
                     .ReturnsAsync(SamplePatient(createdBy: "doctor-2"));

        var (result, _, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_AdminCanAnalyzeAnyPatient()
    {
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
        // Patient créé par un autre médecin
        SetupHappyPath(SamplePatient(createdBy: "other-doctor"));

        var (result, _, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.NotNull(result);
    }

    [Fact]
    public async Task ExecuteAsync_DicomPathNotFound_ReturnsError()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(ValidPatientId, default))
                     .ReturnsAsync(SamplePatient());
        _storage.Setup(s => s.ExistsAsync(ValidDicomPath, default))
                .ReturnsAsync(false);

        var (result, _, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("introuvable", error, StringComparison.OrdinalIgnoreCase);

        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_WithFineTuned_SetsCorrectVariant()
    {
        SetupHappyPath();

        var (result, _, _) = await Sut().ExecuteAsync(ValidRequest("finetuned"));

        Assert.Equal("finetuned", result!.ModelVariant);
    }

    [Fact]
    public async Task ExecuteAsync_CaseInsensitiveModelVariant_Accepted()
    {
        SetupHappyPath();

        var (result, _, error) = await Sut().ExecuteAsync(ValidRequest("BASE"));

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
    public async Task ExecuteAsync_DuplicatePendingAnalysis_ReturnsExistingWithoutEnqueue()
    {
        SetupHappyPath();
        var existingAnalysis = Analysis.Create(ValidPatientId, ValidDicomPath);
        _analysisQuery.Setup(r => r.GetByPatientIdAsync(ValidPatientId, null, default))
                      .ReturnsAsync([existingAnalysis]);

        var (result, isNew, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.False(isNew);  // doublon : pas à re-enqueuer
        Assert.NotNull(result);
        Assert.Equal(existingAnalysis.Id.ToString(), result.Id);
        _analysisCmd.Verify(c => c.AddAsync(It.IsAny<Analysis>(), default), Times.Never);
    }
}
