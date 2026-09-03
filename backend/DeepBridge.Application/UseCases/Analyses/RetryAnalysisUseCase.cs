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
            return (null, "Analyse non trouvée.");

        if (analysis.Status != AnalysisStatus.Failed)
            return (null, $"Seules les analyses échouées peuvent être relancées (statut actuel : {analysis.Status}).");

        analysis.MarkPending();
        await command.UpdateAsync(analysis, ct);

        if (!queue.TryEnqueue(analysis.Id))
            return (null, "File d'attente pleine — réessayez dans quelques instants.");

        return (AnalysisDto.FromEntity(analysis), null);
    }
}
