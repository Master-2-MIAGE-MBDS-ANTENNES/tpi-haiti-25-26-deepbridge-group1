using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using System.Collections.Concurrent;

namespace DeepBridge.Infrastructure.BackgroundJobs;

public class AnalysisProcessorService(IServiceScopeFactory scopeFactory, ILogger<AnalysisProcessorService> logger)
    : BackgroundService
{
    private readonly ConcurrentQueue<Guid> _queue = new();

    public void EnqueueAnalysis(Guid analysisId) => _queue.Enqueue(analysisId);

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
        catch (OperationCanceledException)
        {
            // Normal shutdown — not an error
        }
    }

    private async Task ProcessAsync(Guid analysisId, CancellationToken ct)
    {
        using var scope = scopeFactory.CreateScope();
        var repo = scope.ServiceProvider.GetRequiredService<IAnalysisRepository>();

        try
        {
            var analysis = await repo.GetByIdAsync(analysisId, ct);
            if (analysis is null) return;

            logger.LogInformation("Analysis {Id} starting", analysisId);
            analysis.MarkRunning();
            await repo.UpdateAsync(analysis, ct);

            await Task.Delay(TimeSpan.FromSeconds(8), ct);

            analysis.Complete(
                rightCarotid: new StenosisResult(2.1, 5.2, 6.1, 59, 69, "moderate"),
                leftCarotid:  new StenosisResult(3.9, 5.1, 6.0, 22, 35, "mild"),
                successProbability: 0.84,
                complicationRisk: 0.05,
                recommendation: "surgery",
                recommendationRationale: "Sténose modérée, chirurgie recommandée.",
                llmReport: "## Rapport\n\nSténose modérée détectée. Chirurgie recommandée.");

            await repo.UpdateAsync(analysis, ct);
            logger.LogInformation("Analysis {Id} completed", analysisId);
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            logger.LogError(ex, "Analysis {Id} failed", analysisId);
            using var scope2 = scopeFactory.CreateScope();
            var repo2 = scope2.ServiceProvider.GetRequiredService<IAnalysisRepository>();
            var analysis = await repo2.GetByIdAsync(analysisId, ct);
            if (analysis is not null)
            {
                analysis.Fail();
                await repo2.UpdateAsync(analysis, ct);
            }
        }
    }
}
