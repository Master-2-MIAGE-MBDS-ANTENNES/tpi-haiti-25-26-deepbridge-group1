using System.Net.Http.Json;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.ML;

/// <summary>
/// Relais vers <c>GET /segment/status</c> du worker ML.
///
/// On ne rend JAMAIS <c>available: true</c> par défaut : mieux vaut un bouton éteint
/// qu'un bouton qui promet MedSAM2 et rend une erreur au premier clic. Un worker
/// injoignable est donc une réponse 200 qui dit pourquoi, et non une 502 — l'écran
/// affiche <c>reason</c>, et le reste de l'application continue de fonctionner.
/// </summary>
public class MlWorkerSegmentationStatus(HttpClient http, ILogger<MlWorkerSegmentationStatus> logger)
    : ISegmentationStatusProvider
{
    public async Task<SegmentationStatusDto> GetStatusAsync(CancellationToken ct = default)
    {
        try
        {
            var status = await http.GetFromJsonAsync<SegmentationStatusDto>("/segment/status", ct);
            return status ?? Unavailable("le worker ML a rendu une réponse vide");
        }
        catch (Exception exc) when (exc is HttpRequestException or TaskCanceledException
                                        or NotSupportedException or System.Text.Json.JsonException)
        {
            logger.LogWarning(exc, "Statut de segmentation indisponible");
            return Unavailable($"worker ML injoignable ({exc.GetType().Name})");
        }
    }

    private static SegmentationStatusDto Unavailable(string reason) =>
        new() { Available = false, Reason = reason };
}
