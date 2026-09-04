using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.ValueObjects;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class GetAnalysisUseCaseTests
{
    private readonly Mock<IAnalysisQueryRepository> _repo         = new();
    private readonly Mock<IPatientQueryRepository>  _patientQuery = new();
    private readonly Mock<ICurrentUserService>      _currentUser  = new();

    public GetAnalysisUseCaseTests()
    {
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
    }

    private GetAnalysisUseCase Sut() => new(_repo.Object, _patientQuery.Object, _currentUser.Object);

    [Fact]
    public async Task ExecuteAsync_AnalysisFound_ReturnsDto()
    {
        var analysis = Analysis.Create(Guid.NewGuid(), "/data/serie1");
        _repo.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);

        var result = await Sut().ExecuteAsync(analysis.Id);

        Assert.NotNull(result);
        Assert.Equal(analysis.Id.ToString(), result.Id);
        Assert.Equal("pending",              result.Status);
    }

    [Fact]
    public async Task ExecuteAsync_AnalysisNotFound_ReturnsNull()
    {
        var id = Guid.NewGuid();
        _repo.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Analysis?)null);

        var result = await Sut().ExecuteAsync(id);

        Assert.Null(result);
    }

    [Fact]
    public async Task ExecuteAsync_CompletedAnalysis_MapsResultsCorrectly()
    {
        var analysis = Analysis.Create(Guid.NewGuid(), "/data/serie1");
        analysis.MarkRunning();
        analysis.Complete(
            rightCarotid:            new StenosisResult(2.1, 5.2, 6.0, 60, 65, "moderate"),
            leftCarotid:             new StenosisResult(1.5, 5.0, 5.8, 30, 35, "mild"),
            successProbability:      0.84,
            complicationRisk:        0.05,
            recommendation:          "surgery",
            recommendationRationale: "NASCET 60%",
            llmReport:               "# Rapport",
            modelRequested:          "base",
            modelUsed:               "base",
            warnings:                []);

        _repo.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);

        var result = await Sut().ExecuteAsync(analysis.Id);

        Assert.NotNull(result);
        Assert.Equal("completed", result.Status);
        Assert.NotNull(result.RightCarotid);
        Assert.Equal(60,         result.RightCarotid.NascetPercent);
        Assert.Equal("moderate", result.RightCarotid.Severity);
        Assert.NotNull(result.LeftCarotid);
        Assert.Equal(30,         result.LeftCarotid.NascetPercent);
        Assert.Equal("surgery",  result.Recommendation);
        Assert.Equal(0.84,       result.SuccessProbability);
    }

    [Fact]
    public async Task ExecuteAsync_FailedAnalysis_MapsErrorMessage()
    {
        var analysis = Analysis.Create(Guid.NewGuid(), "/data/serie1");
        analysis.Fail("Segmentation impossible");
        _repo.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);

        var result = await Sut().ExecuteAsync(analysis.Id);

        Assert.NotNull(result);
        Assert.Equal("failed",                 result.Status);
        Assert.Equal("Segmentation impossible", result.ErrorMessage);
    }
}
