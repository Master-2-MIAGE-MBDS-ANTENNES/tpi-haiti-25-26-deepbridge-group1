using DeepBridge.Application.Ports;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using System.Collections.Concurrent;
using System.Threading;

namespace DeepBridge.Infrastructure.BackgroundJobs;

public class AnalysisProcessorService(IServiceScopeFactory scopeFactory, ILogger<AnalysisProcessorService> logger)
    : BackgroundService, IAnalysisQueue
{
    private readonly ConcurrentQueue<Guid> _queue = new();

    public void Enqueue(Guid analysisId) => _queue.Enqueue(analysisId);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            while (!stoppingToken.IsCancellationRequested)
            {
                if (_queue.TryDequeue(out var analysisId))
                    _ = ProcessAsync(analysisId, stoppingToken);

                await Task.Delay(500, stoppingToken);
            }
        }
        catch (OperationCanceledException) { }
    }

    private async Task ProcessAsync(Guid analysisId, CancellationToken ct)
    {
        using var scope = scopeFactory.CreateScope();
        var queryRepo   = scope.ServiceProvider.GetRequiredService<IAnalysisQueryRepository>();
        var cmdRepo     = scope.ServiceProvider.GetRequiredService<IAnalysisCommandRepository>();
        var engine      = scope.ServiceProvider.GetRequiredService<IAnalysisEngine>();
        var patientRepo = scope.ServiceProvider.GetRequiredService<IPatientQueryRepository>();
        var emailSvc    = scope.ServiceProvider.GetRequiredService<IEmailService>();

        try
        {
            var analysis = await queryRepo.GetByIdAsync(analysisId, ct);
            if (analysis is null) return;

            logger.LogInformation("Analysis {Id} starting", analysisId);
            analysis.MarkRunning();
            await cmdRepo.UpdateAsync(analysis, ct);

            var result = await engine.AnalyzeAsync(analysisId, analysis.PatientId,
                                                   analysis.DicomPath, analysis.ModelVariant, ct);

            analysis.Complete(
                result.RightCarotid,
                result.LeftCarotid,
                result.SuccessProbability,
                result.ComplicationRisk,
                result.Recommendation,
                result.RecommendationRationale,
                result.LlmReport,
                result.ModelRequested,
                result.ModelUsed,
                result.Warnings);

            await cmdRepo.UpdateAsync(analysis, ct);
            logger.LogInformation("Analysis {Id} completed", analysisId);

            var patient = await patientRepo.GetByIdAsync(analysis.PatientId, ct);
            if (patient is not null)
            {
                try { await emailSvc.SendAnalysisResultAsync(analysis, patient, ct); }
                catch (Exception ex) { logger.LogWarning(ex, "Échec envoi email pour analyse {Id}.", analysisId); }
            }
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            logger.LogError(ex, "Analysis {Id} failed", analysisId);
            using var failScope = scopeFactory.CreateScope();
            var failQuery = failScope.ServiceProvider.GetRequiredService<IAnalysisQueryRepository>();
            var failCmd   = failScope.ServiceProvider.GetRequiredService<IAnalysisCommandRepository>();
            var analysis  = await failQuery.GetByIdAsync(analysisId, ct);
            if (analysis is not null)
            {
                analysis.Fail(ex.Message);
                await failCmd.UpdateAsync(analysis, ct);
            }
        }
    }
}
