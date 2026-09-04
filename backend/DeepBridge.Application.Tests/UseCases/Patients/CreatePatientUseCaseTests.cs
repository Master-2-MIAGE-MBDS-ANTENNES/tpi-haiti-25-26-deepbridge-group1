using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class CreatePatientUseCaseTests
{
    private readonly Mock<IPatientQueryRepository>   _query       = new();
    private readonly Mock<IPatientCommandRepository> _command     = new();
    private readonly Mock<ICurrentUserService>       _currentUser = new();

    public CreatePatientUseCaseTests()
    {
        _currentUser.Setup(u => u.UserId).Returns("doctor-1");
        _currentUser.Setup(u => u.UserName).Returns("dr.dupont");
        _currentUser.Setup(u => u.IsAdmin).Returns(false);
    }

    private CreatePatientUseCase Sut() => new(_query.Object, _command.Object, _currentUser.Object, NullLogger<CreatePatientUseCase>.Instance);

    private static CreatePatientRequest ValidRequest(string mrn = "CHU-001") => new(
        FirstName:           "Jean",
        LastName:            "Dupont",
        MedicalRecordNumber: mrn,
        DateOfBirth:         "1985-06-15",
        Sex:                 "M",
        Symptomatic:         false,
        RiskFactors:         ["HTA"],
        Notes:               "RAS",
        Email:               "jean@example.com");

    [Fact]
    public async Task ExecuteAsync_ValidRequest_ReturnsPatientDto()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync("CHU-001", default))
              .ReturnsAsync(false);

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal("Jean",    result.FirstName);
        Assert.Equal("Dupont",  result.LastName);
        Assert.Equal("CHU-001", result.MedicalRecordNumber);
        Assert.Equal("1985-06-15", result.DateOfBirth);

        _command.Verify(c => c.AddAsync(It.IsAny<Patient>(), default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_DuplicateMrn_ReturnsError()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync("CHU-001", default))
              .ReturnsAsync(true);

        var (result, error) = await Sut().ExecuteAsync(ValidRequest());

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains("CHU-001", error);

        _command.Verify(c => c.AddAsync(It.IsAny<Patient>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_NullDateOfBirth_CreatesPatientsWithNullDob()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync(It.IsAny<string>(), default))
              .ReturnsAsync(false);

        var req = ValidRequest() with { DateOfBirth = null };
        var (result, error) = await Sut().ExecuteAsync(req);

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Null(result.DateOfBirth);
    }

    [Fact]
    public async Task ExecuteAsync_NullSex_DefaultsToM()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync(It.IsAny<string>(), default))
              .ReturnsAsync(false);

        var req = ValidRequest() with { Sex = null };
        var (result, _) = await Sut().ExecuteAsync(req);

        Assert.Equal("M", result!.Sex);
    }

    [Fact]
    public async Task ExecuteAsync_NullRiskFactors_CreatesWithEmptyList()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync(It.IsAny<string>(), default))
              .ReturnsAsync(false);

        var req = ValidRequest() with { RiskFactors = null };
        var (result, _) = await Sut().ExecuteAsync(req);

        Assert.NotNull(result);
        Assert.Empty(result.RiskFactors);
    }

    [Fact]
    public async Task ExecuteAsync_CallsAddAsync_WithCorrectPatient()
    {
        _query.Setup(r => r.ExistsByMedicalRecordNumberAsync(It.IsAny<string>(), default))
              .ReturnsAsync(false);

        Patient? captured = null;
        _command.Setup(c => c.AddAsync(It.IsAny<Patient>(), default))
                .Callback<Patient, CancellationToken>((p, _) => captured = p);

        await Sut().ExecuteAsync(ValidRequest());

        Assert.NotNull(captured);
        Assert.Equal("Jean",    captured.FirstName);
        Assert.Equal("CHU-001", captured.MedicalRecordNumber);
        Assert.Equal(new DateOnly(1985, 6, 15), captured.DateOfBirth);
    }
}
