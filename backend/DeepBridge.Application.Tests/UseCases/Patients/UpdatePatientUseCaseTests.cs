using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class UpdatePatientUseCaseTests
{
    private readonly Mock<IPatientQueryRepository>   _query       = new();
    private readonly Mock<IPatientCommandRepository> _command     = new();
    private readonly Mock<ICurrentUserService>       _currentUser = new();

    public UpdatePatientUseCaseTests()
    {
        // Par défaut : admin (pas de restriction)
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
        _currentUser.Setup(u => u.UserId).Returns("admin-user");
        _currentUser.Setup(u => u.UserName).Returns("admin");
    }

    private UpdatePatientUseCase Sut() => new(_query.Object, _command.Object, _currentUser.Object, NullLogger<UpdatePatientUseCase>.Instance);

    private static Patient SamplePatient() =>
        Patient.Create("Jean", "Dupont", "CHU-001",
            sex: "M", symptomatic: false, notes: "initial");

    [Fact]
    public async Task ExecuteAsync_PatientFound_ReturnsUpdatedDto()
    {
        var patient = SamplePatient();
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var req = new UpdatePatientRequest(
            FirstName: "Pierre", LastName: null, MedicalRecordNumber: null,
            DateOfBirth: null, Sex: "F", Symptomatic: null,
            RiskFactors: null, Notes: "modifié", Email: null);

        var (result, error) = await Sut().ExecuteAsync(patient.Id, req);

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal("Pierre",  result.FirstName);
        Assert.Equal("Dupont",  result.LastName);   // inchangé
        Assert.Equal("F",       result.Sex);
        Assert.Equal("modifié", result.Notes);

        _command.Verify(c => c.UpdateAsync(patient, default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_PatientNotFound_ReturnsNullResult()
    {
        var id = Guid.NewGuid();
        _query.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Patient?)null);

        var req = new UpdatePatientRequest("Pierre", null, null, null, null, null, null, null, null);
        var (result, error) = await Sut().ExecuteAsync(id, req);

        Assert.Null(result);
        Assert.Null(error);
        _command.Verify(c => c.UpdateAsync(It.IsAny<Patient>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_WithDateOfBirth_ParsesCorrectly()
    {
        var patient = SamplePatient();
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var req = new UpdatePatientRequest(null, null, null, "1990-03-25", null, null, null, null, null);
        var (result, _) = await Sut().ExecuteAsync(patient.Id, req);

        Assert.Equal("1990-03-25", result!.DateOfBirth);
    }

    [Fact]
    public async Task ExecuteAsync_WithNullDateOfBirth_DoesNotChangeDob()
    {
        var dob = new DateOnly(1985, 1, 1);
        var patient = Patient.Create("Jean", "Dupont", "CHU-001", dateOfBirth: dob);
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var req = new UpdatePatientRequest("Pierre", null, null, null, null, null, null, null, null);
        var (result, _) = await Sut().ExecuteAsync(patient.Id, req);

        Assert.Equal("1985-01-01", result!.DateOfBirth);
    }
}
