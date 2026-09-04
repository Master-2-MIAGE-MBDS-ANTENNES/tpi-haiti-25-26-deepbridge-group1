using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class GetPatientAnalysesUseCaseTests
{
    private readonly Mock<IAnalysisQueryRepository> _repo         = new();
    private readonly Mock<IPatientQueryRepository>  _patientQuery = new();
    private readonly Mock<ICurrentUserService>      _currentUser  = new();

    private static readonly Guid PatientId = Guid.NewGuid();

    public GetPatientAnalysesUseCaseTests()
    {
        _currentUser.Setup(u => u.UserId).Returns("doctor-1");
        _currentUser.Setup(u => u.IsAdmin).Returns(false);
    }

    private GetPatientAnalysesUseCase Sut() =>
        new(_repo.Object, _patientQuery.Object, _currentUser.Object);

    private static Analysis MakeAnalysis(Guid patientId) =>
        Analysis.Create(patientId, "/data/uploads/dicom/p1/s1");

    private static Patient OwnPatient() =>
        Patient.Create("Jean", "Dupont", "CHU-001", createdBy: "doctor-1");

    [Fact]
    public async Task ExecuteAsync_ReturnsAnalysesMappedToDtos()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(OwnPatient());
        var analyses = new List<Analysis> { MakeAnalysis(PatientId), MakeAnalysis(PatientId) };
        _repo.Setup(r => r.GetByPatientIdAsync(PatientId, null, default)).ReturnsAsync(analyses);

        var (result, error) = await Sut().ExecuteAsync(PatientId);

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal(2, result.Count);
        Assert.All(result, dto => Assert.Equal("pending", dto.Status));
    }

    [Fact]
    public async Task ExecuteAsync_NoAnalyses_ReturnsEmptyList()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(OwnPatient());
        _repo.Setup(r => r.GetByPatientIdAsync(PatientId, null, default)).ReturnsAsync([]);

        var (result, error) = await Sut().ExecuteAsync(PatientId);

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Empty(result);
    }

    [Fact]
    public async Task ExecuteAsync_PatientNotFound_ReturnsError()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync((Patient?)null);

        var (result, error) = await Sut().ExecuteAsync(PatientId);

        Assert.Null(result);
        Assert.NotNull(error);
    }

    [Fact]
    public async Task ExecuteAsync_PatientOwnedByOtherDoctor_ReturnsError()
    {
        var otherPatient = Patient.Create("Marie", "Martin", "CHU-002", createdBy: "doctor-2");
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(otherPatient);

        var (result, error) = await Sut().ExecuteAsync(PatientId);

        Assert.Null(result);
        Assert.NotNull(error);
        _repo.Verify(r => r.GetByPatientIdAsync(It.IsAny<Guid>(), It.IsAny<AnalysisStatus?>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_AdminSeesAnyPatient()
    {
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
        var otherPatient = Patient.Create("Marie", "Martin", "CHU-002", createdBy: "doctor-2");
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(otherPatient);
        _repo.Setup(r => r.GetByPatientIdAsync(PatientId, null, default)).ReturnsAsync([]);

        var (result, error) = await Sut().ExecuteAsync(PatientId);

        Assert.Null(error);
        Assert.NotNull(result);
    }

    [Fact]
    public async Task ExecuteAsync_WithStatusFilter_PassesStatusToRepo()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(OwnPatient());
        _repo.Setup(r => r.GetByPatientIdAsync(PatientId, AnalysisStatus.Failed, default))
             .ReturnsAsync([]);

        await Sut().ExecuteAsync(PatientId, AnalysisStatus.Failed);

        _repo.Verify(r => r.GetByPatientIdAsync(PatientId, AnalysisStatus.Failed, default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_WithoutStatusFilter_PassesNullToRepo()
    {
        _patientQuery.Setup(r => r.GetByIdAsync(PatientId, default)).ReturnsAsync(OwnPatient());
        _repo.Setup(r => r.GetByPatientIdAsync(PatientId, null, default)).ReturnsAsync([]);

        await Sut().ExecuteAsync(PatientId);

        _repo.Verify(r => r.GetByPatientIdAsync(PatientId, null, default), Times.Once);
    }
}
