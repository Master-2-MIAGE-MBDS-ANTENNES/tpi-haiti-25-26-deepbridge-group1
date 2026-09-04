using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class GetPatientAnalysesUseCaseTests
{
    private readonly Mock<IAnalysisQueryRepository> _repo = new();

    private GetPatientAnalysesUseCase Sut() => new(_repo.Object);

    private static Analysis MakeAnalysis(Guid patientId) =>
        Analysis.Create(patientId, "/data/uploads/dicom/p1/s1");

    [Fact]
    public async Task ExecuteAsync_ReturnsAnalysesMappedToDtos()
    {
        var patientId = Guid.NewGuid();
        var analyses  = new List<Analysis> { MakeAnalysis(patientId), MakeAnalysis(patientId) };
        _repo.Setup(r => r.GetByPatientIdAsync(patientId, null, default)).ReturnsAsync(analyses);

        var result = await Sut().ExecuteAsync(patientId);

        Assert.Equal(2, result.Count);
        Assert.All(result, dto => Assert.Equal("pending", dto.Status));
    }

    [Fact]
    public async Task ExecuteAsync_NoAnalyses_ReturnsEmptyList()
    {
        var patientId = Guid.NewGuid();
        _repo.Setup(r => r.GetByPatientIdAsync(patientId, null, default)).ReturnsAsync([]);

        var result = await Sut().ExecuteAsync(patientId);

        Assert.Empty(result);
    }

    [Fact]
    public async Task ExecuteAsync_WithStatusFilter_PassesStatusToRepo()
    {
        var patientId = Guid.NewGuid();
        _repo.Setup(r => r.GetByPatientIdAsync(patientId, AnalysisStatus.Failed, default))
             .ReturnsAsync([]);

        await Sut().ExecuteAsync(patientId, AnalysisStatus.Failed);

        _repo.Verify(r => r.GetByPatientIdAsync(patientId, AnalysisStatus.Failed, default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_WithoutStatusFilter_PassesNullToRepo()
    {
        var patientId = Guid.NewGuid();
        _repo.Setup(r => r.GetByPatientIdAsync(patientId, null, default)).ReturnsAsync([]);

        await Sut().ExecuteAsync(patientId);

        _repo.Verify(r => r.GetByPatientIdAsync(patientId, null, default), Times.Once);
    }
}
