using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Application.Tests.UseCases.Analyses;

public class DeleteAnalysisUseCaseTests
{
    private readonly Mock<IAnalysisQueryRepository>   _query   = new();
    private readonly Mock<IAnalysisCommandRepository> _command = new();
    private readonly Mock<IFileStorageService>        _storage = new();

    private DeleteAnalysisUseCase Sut() =>
        new(_query.Object, _command.Object, _storage.Object, NullLogger<DeleteAnalysisUseCase>.Instance);

    [Fact]
    public async Task ExecuteAsync_AnalysisFound_SoftDeletesAndCleansOutputs()
    {
        var analysis = Analysis.Create(Guid.NewGuid(), "/data/uploads/dicom/p1/s1");
        _query.Setup(r => r.GetByIdAsync(analysis.Id, default)).ReturnsAsync(analysis);

        var result = await Sut().ExecuteAsync(analysis.Id);

        Assert.True(result);
        _storage.Verify(s => s.DeleteAnalysisOutputsAsync(analysis.Id, default), Times.Once);
        _command.Verify(c => c.DeleteAsync(analysis, default), Times.Once);
    }

    [Fact]
    public async Task ExecuteAsync_AnalysisNotFound_ReturnsFalse()
    {
        var id = Guid.NewGuid();
        _query.Setup(r => r.GetByIdAsync(id, default)).ReturnsAsync((Analysis?)null);

        var result = await Sut().ExecuteAsync(id);

        Assert.False(result);
        _storage.Verify(s => s.DeleteAnalysisOutputsAsync(It.IsAny<Guid>(), default), Times.Never);
        _command.Verify(c => c.DeleteAsync(It.IsAny<Analysis>(), default), Times.Never);
    }
}
