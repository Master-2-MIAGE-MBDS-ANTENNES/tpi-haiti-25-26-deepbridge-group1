using DeepBridge.Application.Common;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class RetryAnalysisUseCaseTests
{
    private readonly Mock<IAnalysisQueryRepository>   _query        = new();
    private readonly Mock<IAnalysisCommandRepository> _command      = new();
    private readonly Mock<IAnalysisQueue>             _queue        = new();
    private readonly Mock<IPatientQueryRepository>    _patientQuery = new();
    private readonly Mock<ICurrentUserService>        _currentUser  = new();

    public RetryAnalysisUseCaseTests()
    {
        _currentUser.Setup(u => u.IsAdmin).Returns(true);
    }

    private RetryAnalysisUseCase Sut() =>
        new(_query.Object, _command.Object, _queue.Object, NullLogger<RetryAnalysisUseCase>.Instance,
            _patientQuery.Object, _currentUser.Object);

    private static Analysis FailedAnalysis()
    {
        var a = Analysis.Create(Guid.NewGuid(), "/data/uploads/dicom/p1/s1");
        a.Fail("erreur précédente");
        return a;
    }

    [Fact]
    public async Task ExecuteAsync_AnalysisNotFound_ReturnsNotFoundError()
    {
        var id = Guid.NewGuid();
        _query.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Analysis?)null);

        var (result, error) = await Sut().ExecuteAsync(id);

        Assert.Null(result);
        Assert.Equal(Messages.Analysis.NotFound, error);
        _command.Verify(c => c.UpdateAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Theory]
    [InlineData(AnalysisStatus.Pending)]
    [InlineData(AnalysisStatus.Running)]
    [InlineData(AnalysisStatus.Completed)]
    public async Task ExecuteAsync_AnalysisNotFailed_ReturnsInvalidStatusError(AnalysisStatus status)
    {
        var analysis = Analysis.Create(Guid.NewGuid(), "/data/uploads/dicom/p1/s1");
        if (status == AnalysisStatus.Running)  analysis.MarkRunning();
        if (status == AnalysisStatus.Completed) analysis.Complete(null, null, 0.9, 0.1, "ok", "ok", "ok");

        _query.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);

        var (result, error) = await Sut().ExecuteAsync(analysis.Id);

        Assert.Null(result);
        Assert.NotNull(error);
        Assert.Contains(status.ToString(), error, StringComparison.OrdinalIgnoreCase);
        _command.Verify(c => c.UpdateAsync(It.IsAny<Analysis>(), default), Times.Never);
    }

    [Fact]
    public async Task ExecuteAsync_ValidRetry_SetsStatusToPendingAndEnqueues()
    {
        var analysis = FailedAnalysis();
        _query.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);
        _queue.Setup(q => q.TryEnqueue(analysis.Id)).Returns(true);

        var (result, error) = await Sut().ExecuteAsync(analysis.Id);

        Assert.Null(error);
        Assert.NotNull(result);
        Assert.Equal("pending", result.Status);
        _command.Verify(c => c.UpdateAsync(analysis, default), Times.Once);
        _queue.Verify(q => q.TryEnqueue(analysis.Id), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_QueueFull_RevertsToFailedAndReturnsError()
    {
        var analysis = FailedAnalysis();
        _query.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);
        _queue.Setup(q => q.TryEnqueue(analysis.Id)).Returns(false);

        var (result, error) = await Sut().ExecuteAsync(analysis.Id);

        Assert.Null(result);
        Assert.Equal(Messages.Analysis.QueueFull, error);
        // UpdateAsync appelé deux fois : passage en Pending puis revert en Failed
        _command.Verify(c => c.UpdateAsync(analysis, default), Times.Exactly(2));
        Assert.Equal(AnalysisStatus.Failed, analysis.Status);
    }
}
