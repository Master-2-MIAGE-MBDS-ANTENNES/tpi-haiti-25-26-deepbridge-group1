using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class GetPatientUseCaseTests
{
    private readonly Mock<IPatientQueryRepository> _repo        = new();
    private readonly Mock<ICurrentUserService>     _currentUser = new();

    public GetPatientUseCaseTests()
    {
        // Par défaut : admin (pas de restriction par médecin)
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
        _currentUser.Setup(u => u.UserId).Returns("admin-user");
    }

    private GetPatientUseCase Sut() => new(_repo.Object, _currentUser.Object);

    [Fact]
    public async Task ExecuteAsync_PatientExists_ReturnsDto()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001");
        _repo.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var result = await Sut().ExecuteAsync(patient.Id);

        Assert.NotNull(result);
        Assert.Equal(patient.Id.ToString(), result.Id);
        Assert.Equal("Jean",   result.FirstName);
        Assert.Equal("Dupont", result.LastName);
    }

    [Fact]
    public async Task ExecuteAsync_PatientNotFound_ReturnsNull()
    {
        var id = Guid.NewGuid();
        _repo.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Patient?)null);

        var result = await Sut().ExecuteAsync(id);

        Assert.Null(result);
    }

    [Fact]
    public async Task ExecuteAsync_MapsAllDtoFields()
    {
        var dob     = new DateOnly(1990, 5, 20);
        var patient = Patient.Create("Marie", "Curie", "CHU-002",
            dateOfBirth: dob,
            sex: "F",
            symptomatic: true,
            riskFactors: ["Tabac", "HTA"],
            notes: "Suivi régulier",
            email: "marie@example.com");
        _repo.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var result = await Sut().ExecuteAsync(patient.Id);

        Assert.NotNull(result);
        Assert.Equal("Marie",             result.FirstName);
        Assert.Equal("Curie",             result.LastName);
        Assert.Equal("CHU-002",           result.MedicalRecordNumber);
        Assert.Equal("1990-05-20",        result.DateOfBirth);
        Assert.Equal("F",                 result.Sex);
        Assert.True(result.Symptomatic);
        Assert.Equal(["Tabac", "HTA"],    result.RiskFactors);
        Assert.Equal("Suivi régulier",    result.Notes);
        Assert.Equal("marie@example.com", result.Email);
    }

    [Fact]
    public async Task ExecuteAsync_DoctorCannotSeeOtherDoctorPatient_ReturnsNull()
    {
        _currentUser.Setup(u => u.IsAdmin).Returns(false);
        _currentUser.Setup(u => u.UserId).Returns("doctor-A");

        var patient = Patient.Create("Jean", "Dupont", "CHU-001", createdBy: "doctor-B");
        _repo.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

        var result = await Sut().ExecuteAsync(patient.Id);

        Assert.Null(result);
    }
}
