using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class RetryAnalysisUseCase(
    IAnalysisQueryRepository query,
    IAnalysisCommandRepository command,
    IAnalysisQueue queue)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var analysis = await query.GetByIdAsync(id, ct);
        if (analysis is null)
            return (null, Messages.Analysis.NotFound);

        if (analysis.Status != AnalysisStatus.Failed)
            return (null, Messages.Analysis.InvalidStatusForRetry(analysis.Status.ToString()));

        analysis.MarkPending();
        await command.UpdateAsync(analysis, ct);

        if (!queue.TryEnqueue(analysis.Id))
            return (null, Messages.Analysis.QueueFull);

        return (AnalysisDto.FromEntity(analysis), null);
    }
}
