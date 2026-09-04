using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Analyses;

public class RetryAnalysisUseCase(
    IAnalysisQueryRepository query,
    IAnalysisCommandRepository command,
    IAnalysisQueue queue,
    ILogger<RetryAnalysisUseCase> logger,
    IPatientQueryRepository patientQuery,
    ICurrentUserService currentUser)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var analysis = await query.GetByIdAsync(id, ct);
        if (analysis is null)
        {
            logger.LogWarning("Retry refusé — analyse introuvable : {AnalysisId}", id);
            return (null, Messages.Analysis.NotFound);
        }

        if (!currentUser.IsAdmin)
        {
            var patient = await patientQuery.GetByIdAsync(analysis.PatientId, ct);
            if (patient?.CreatedBy != currentUser.UserId)
            {
                logger.LogWarning("Retry refusé — accès interdit à l'analyse {AnalysisId} par {UserId}", id, currentUser.UserId);
                return (null, Messages.Analysis.NotFound);
            }
        }

        if (analysis.Status != AnalysisStatus.Failed)
        {
            logger.LogWarning("Retry refusé — analyse {AnalysisId} en statut {Status} (attendu : Failed)",
                id, analysis.Status);
            return (null, Messages.Analysis.InvalidStatusForRetry(analysis.Status.ToString()));
        }

        analysis.MarkPending();
        await command.UpdateAsync(analysis, ct);

        if (!queue.TryEnqueue(analysis.Id))
        {
            // Revert : l'analyse ne doit pas rester Pending sans être dans la queue
            analysis.Fail(Messages.Analysis.QueueFull);
            await command.UpdateAsync(analysis, ct);
            logger.LogWarning("Retry refusé — file d'attente pleine pour analyse {AnalysisId}", id);
            return (null, Messages.Analysis.QueueFull);
        }

        logger.LogInformation("Analyse relancée : {AnalysisId}", id);
        return (AnalysisDto.FromEntity(analysis), null);
    }
}
