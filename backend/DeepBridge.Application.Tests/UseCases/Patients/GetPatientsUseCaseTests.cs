using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Domain.Entities;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Patients;

public class GetPatientsUseCaseTests
{
    private readonly Mock<IPatientQueryRepository> _repo = new();

    private GetPatientsUseCase Sut() => new(_repo.Object);

    [Fact]
    public async Task ExecuteAsync_ReturnsItemsAndTotal()
    {
        var patients = new List<Patient>
        {
            Patient.Create("Jean", "Dupont", "CHU-001"),
            Patient.Create("Marie", "Curie",  "CHU-002"),
        };
        _repo.Setup(r => r.GetAllAsync(null, 0, 20, default)).ReturnsAsync(patients);
        _repo.Setup(r => r.CountAsync(null, default)).ReturnsAsync(42);

        var (items, total) = await Sut().ExecuteAsync(null, 0, 20);

        Assert.Equal(2,  items.Count);
        Assert.Equal(42, total);
    }

    [Fact]
    public async Task ExecuteAsync_EmptyList_ReturnsZeroTotal()
    {
        _repo.Setup(r => r.GetAllAsync(null, 0, 20, default)).ReturnsAsync([]);
        _repo.Setup(r => r.CountAsync(null, default)).ReturnsAsync(0);

        var (items, total) = await Sut().ExecuteAsync(null, 0, 20);

        Assert.Empty(items);
        Assert.Equal(0, total);
    }

    [Fact]
    public async Task ExecuteAsync_WithSearch_PassesSearchToRepo()
    {
        const string search = "Dupont";
        _repo.Setup(r => r.GetAllAsync(search, 0, 10, default)).ReturnsAsync([]);
        _repo.Setup(r => r.CountAsync(search, default)).ReturnsAsync(0);

        await Sut().ExecuteAsync(search, 0, 10);

        _repo.Verify(r => r.GetAllAsync(search, 0, 10, default), Times.Once);
        _repo.Verify(r => r.CountAsync(search, default),         Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_MapsToDtos()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001");
        _repo.Setup(r => r.GetAllAsync(null, 0, 20, default)).ReturnsAsync([patient]);
        _repo.Setup(r => r.CountAsync(null, default)).ReturnsAsync(1);

        var (items, _) = await Sut().ExecuteAsync(null, 0, 20);

        Assert.Equal("Jean",    items[0].FirstName);
        Assert.Equal("Dupont",  items[0].LastName);
        Assert.Equal("CHU-001", items[0].MedicalRecordNumber);
    }
}
