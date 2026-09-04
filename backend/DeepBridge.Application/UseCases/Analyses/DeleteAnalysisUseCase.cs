using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Analyses;

public class DeleteAnalysisUseCase(
    IAnalysisQueryRepository query,
    IAnalysisCommandRepository command,
    IFileStorageService storage,
    ILogger<DeleteAnalysisUseCase> logger)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var analysis = await query.GetByIdAsync(id, ct);
        if (analysis is null) return false;

        await storage.DeleteAnalysisOutputsAsync(id, ct);
        await command.DeleteAsync(analysis, ct);

        logger.LogInformation("Analyse supprimée (soft) : {AnalysisId} (patient={PatientId})",
            id, analysis.PatientId);

        return true;
    }
}
