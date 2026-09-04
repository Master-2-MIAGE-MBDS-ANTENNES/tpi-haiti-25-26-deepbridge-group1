using DeepBridge.Application.Common;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using System.Threading.Channels;

namespace DeepBridge.Infrastructure.BackgroundJobs;

public class AnalysisProcessorService(IServiceScopeFactory scopeFactory, ILogger<AnalysisProcessorService> logger)
    : BackgroundService, IAnalysisQueue
{
    private readonly Channel<Guid> _channel = Channel.CreateBounded<Guid>(
        new BoundedChannelOptions(500)
        {
            FullMode    = BoundedChannelFullMode.DropWrite,
            SingleReader = true,
        });

    public bool TryEnqueue(Guid analysisId) => _channel.Writer.TryWrite(analysisId);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        await foreach (var analysisId in _channel.Reader.ReadAllAsync(stoppingToken))
            await ProcessAsync(analysisId, stoppingToken);
    }

    // Légèrement supérieur au timeout du client HTTP ML (10 min) pour couvrir les overhead
    // DB + email, et attraper les cas où le client HTTP lui-même bloquerait au-delà de son
    // propre timeout (lecture infinie sans données, par exemple).
    private static readonly TimeSpan ProcessingTimeout = TimeSpan.FromMinutes(15);

    private async Task ProcessAsync(Guid analysisId, CancellationToken ct)
    {
        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeoutCts.CancelAfter(ProcessingTimeout);
        var processCt = timeoutCts.Token;

        using var scope = scopeFactory.CreateScope();
        var queryRepo   = scope.ServiceProvider.GetRequiredService<IAnalysisQueryRepository>();
        var cmdRepo     = scope.ServiceProvider.GetRequiredService<IAnalysisCommandRepository>();
        var engine      = scope.ServiceProvider.GetRequiredService<IAnalysisEngine>();
        var patientRepo = scope.ServiceProvider.GetRequiredService<IPatientQueryRepository>();
        var emailSvc    = scope.ServiceProvider.GetRequiredService<IEmailService>();

        try
        {
            var analysis = await queryRepo.GetByIdAsync(analysisId, processCt);
            if (analysis is null) return;

            logger.LogInformation("Analysis {Id} starting", analysisId);
            analysis.MarkRunning();
            await cmdRepo.UpdateAsync(analysis, processCt);

            var result = await engine.AnalyzeAsync(analysisId, analysis.PatientId,
                                                   analysis.DicomPath, analysis.ModelVariant, processCt);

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

            await cmdRepo.UpdateAsync(analysis, processCt);
            logger.LogInformation("Analysis {Id} completed", analysisId);

            var patient = await patientRepo.GetByIdAsync(analysis.PatientId, processCt);
            if (patient is not null)
            {
                try { await emailSvc.SendAnalysisResultAsync(analysis, patient, processCt); }
                catch (Exception ex) { logger.LogWarning(ex, "Échec envoi email pour analyse {Id}.", analysisId); }
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            // Arrêt du host — ne pas marquer Failed, la recovery au prochain démarrage
            // re-mettra l'analyse en Pending.
            throw;
        }
        catch (Exception ex)
        {
            var message = ex switch
            {
                OperationCanceledException                          => Messages.Analysis.Timeout(ProcessingTimeout.TotalMinutes),
                _ when ex.GetType().Name.Contains("BrokenCircuit") => Messages.Analysis.WorkerUnavailable,
                _                                                   => ex.Message,
            };

            logger.LogError(ex, "Analysis {Id} failed — {Message}", analysisId, message);

            using var failScope = scopeFactory.CreateScope();
            var failQuery = failScope.ServiceProvider.GetRequiredService<IAnalysisQueryRepository>();
            var failCmd   = failScope.ServiceProvider.GetRequiredService<IAnalysisCommandRepository>();
            var failed    = await failQuery.GetByIdAsync(analysisId, ct);
            if (failed is not null)
            {
                failed.Fail(message);
                await failCmd.UpdateAsync(failed, ct);
            }
        }
    }
}
