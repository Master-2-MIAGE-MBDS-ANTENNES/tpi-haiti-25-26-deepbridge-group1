using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.Email;

public class NoOpEmailService(ILogger<NoOpEmailService> logger) : IEmailService
{
    public Task SendAnalysisResultAsync(Analysis analysis, Patient patient, CancellationToken ct = default)
    {
        logger.LogWarning(
            "Email non configuré (Email:Host manquant). Résultats de l'analyse {Id} non envoyés à {Email}.",
            analysis.Id, patient.Email ?? "—");
        return Task.CompletedTask;
    }
}
