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
/// Relaie aussi <c>POST /segment/propagate</c>, qui étend une invite aux coupes voisines.
///
/// Un 501 du worker signifie que MedSAM2 n'est pas installé — c'est une
/// fonctionnalité absente, pas une panne, et le message est lisible par le médecin. Un
/// 409 signifie que la mémoire du worker est prise : ni l'un ni l'autre n'est un défaut
/// du service, et les confondre ferait chercher la mauvaise cause.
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
        SegmentPromptWorkerRequestDto request, CancellationToken ct = default)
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

            // 409 : une analyse tourne. Ce n'est pas une panne, et le confondre avec une
            // indisponibilité ferait annoncer au médecin que la fonction est absente
            // alors qu'elle sera là dans une minute.
            if (response.StatusCode == System.Net.HttpStatusCode.Conflict)
            {
                throw new SegmentationBusyException(detail);
            }

            throw new InvalidOperationException(detail);
        }

        return await response.Content.ReadFromJsonAsync<SegmentPromptResponseDto>(JsonOptions, ct)
               ?? throw new InvalidOperationException("Le worker a renvoyé un masque vide.");
    }

    public async Task<SegmentPropagateResponseDto> PropagateAsync(
        SegmentPropagateWorkerRequestDto request, CancellationToken ct = default)
    {
        logger.LogInformation(
            "Propagation MedSAM2 — depuis {Uid}, {Count} coupes vers {Direction}, segment {Index}",
            request.SopInstanceUid, request.SliceCount, request.Direction, request.SegmentIndex);

        var response = await http.PostAsJsonAsync("/segment/propagate", request, JsonOptions, ct);

        if (!response.IsSuccessStatusCode)
        {
            var body = await response.Content.ReadAsStringAsync(ct);
            var detail = MlWorkerAnalysisEngine.WorkerDetail(body)
                         ?? $"Le worker a répondu {(int)response.StatusCode}.";

            logger.LogWarning("Propagation MedSAM2 refusée ({Status}) : {Detail}",
                              (int)response.StatusCode, detail);

            if (response.StatusCode == System.Net.HttpStatusCode.Conflict)
            {
                throw new SegmentationBusyException(detail);
            }

            throw new InvalidOperationException(detail);
        }

        return await response.Content.ReadFromJsonAsync<SegmentPropagateResponseDto>(JsonOptions, ct)
               ?? throw new InvalidOperationException("Le worker n'a renvoyé aucun masque.");
    }
}
