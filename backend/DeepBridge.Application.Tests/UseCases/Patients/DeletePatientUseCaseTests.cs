using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class DeletePatientUseCaseTests
{
    private readonly Mock<IPatientQueryRepository>   _query   = new();
    private readonly Mock<IPatientCommandRepository> _command = new();

    private DeletePatientUseCase Sut() => new(_query.Object, _command.Object, NullLogger<DeletePatientUseCase>.Instance);

    [Fact]
    public async Task ExecuteAsync_PatientFound_DeletesAndReturnsTrue()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001");
        _query.Setup(r => r.GetByIdAsync(patient.Id, default)).ReturnsAsync(patient);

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
    }
}
