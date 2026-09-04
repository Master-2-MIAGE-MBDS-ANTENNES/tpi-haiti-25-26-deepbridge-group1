using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class DeletePatientUseCaseTests
{
    private readonly Mock<IPatientQueryRepository>    _query          = new();
    private readonly Mock<IPatientCommandRepository>  _command        = new();
    private readonly Mock<IAnalysisQueryRepository>   _analysisQuery  = new();
    private readonly Mock<IAnalysisCommandRepository> _analysisCmd    = new();
    private readonly Mock<IFileStorageService>        _storage        = new();
    private readonly Mock<ICurrentUserService>        _currentUser    = new();

    public DeletePatientUseCaseTests()
    {
        // Par défaut : admin (pas de restriction)
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
        _currentUser.Setup(u => u.UserId).Returns("admin-user");
        _currentUser.Setup(u => u.UserName).Returns("admin");
    }

    private DeletePatientUseCase Sut() => new(
        _query.Object, _command.Object,
        _analysisQuery.Object, _analysisCmd.Object,
        _storage.Object,
        _currentUser.Object,
        NullLogger<DeletePatientUseCase>.Instance);

    [Fact]
    public async Task ExecuteAsync_PatientFound_DeletesAndReturnsTrue()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001");
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);
        _analysisQuery.Setup(r => r.GetByPatientIdAsync(patient.Id, null, default))
                      .ReturnsAsync([]);

        var result = await Sut().ExecuteAsync(patient.Id);

        Assert.True(result);
        _command.Verify(c => c.DeleteAsync(patient, default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_PatientNotFound_ReturnsFalse()
    {
        var id = Guid.NewGuid();
        _query.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Patient?)null);

        var result = await Sut().ExecuteAsync(id);

        Assert.False(result);
        _command.Verify(c => c.DeleteAsync(It.IsAny<Patient>(), default), Times.Never);
        _storage.Verify(s => s.DeletePatientDicomAsync(It.IsAny<Guid>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_PatientWithAnalyses_DeletesAnalysesAndFiles()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001");
        var analysis = Analysis.Create(patient.Id, "/data/uploads/dicom/patient1/serie1");
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);
        _analysisQuery.Setup(r => r.GetByPatientIdAsync(patient.Id, null, default))
                      .ReturnsAsync([analysis]);

        await Sut().ExecuteAsync(patient.Id);

        _analysisCmd.Verify(c => c.DeleteAsync(analysis, default), Times.Once);
        _storage.Verify(s => s.DeleteAnalysisOutputsAsync(analysis.Id, default), Times.Once);
        _storage.Verify(s => s.DeletePatientDicomAsync(patient.Id, default), Times.Once);
    }
}
