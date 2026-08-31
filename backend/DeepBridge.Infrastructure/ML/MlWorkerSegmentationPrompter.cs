using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.ML;

/// <summary>
/// Relais vers <c>POST /segment/prompt</c> du worker ML.
///
/// Délai court : MedSAM2 travaille sur une seule coupe, pas un volume.
/// Un 501 du worker signifie que MedSAM2 n'est pas installé — c'est une
/// fonctionnalité absente, pas une panne, et le message est lisible par le médecin.
/// </summary>
public class MlWorkerSegmentationPrompter(HttpClient http, ILogger<MlWorkerSegmentationPrompter> logger)
    : ISegmentationPrompter
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public async Task<SegmentPromptResponseDto> PromptAsync(
        SegmentPromptRequestDto request, CancellationToken ct = default)
    {
        logger.LogInformation("Prompt MedSAM2 — coupe {Uid}, segment {Index}",
                              request.SopInstanceUid, request.SegmentIndex);

        var response = await http.PostAsJsonAsync("/segment/prompt", request, JsonOptions, ct);

        if (!response.IsSuccessStatusCode)
        {
            var body = await response.Content.ReadAsStringAsync(ct);
            var detail = MlWorkerAnalysisEngine.WorkerDetail(body)
                         ?? $"Le worker a répondu {(int)response.StatusCode}.";

            logger.LogWarning("Prompt MedSAM2 refusé ({Status}) : {Detail}",
                              (int)response.StatusCode, detail);

            throw new InvalidOperationException(detail);
        }

        return await response.Content.ReadFromJsonAsync<SegmentPromptResponseDto>(JsonOptions, ct)
               ?? throw new InvalidOperationException("Le worker a renvoyé un masque vide.");
    }
}
