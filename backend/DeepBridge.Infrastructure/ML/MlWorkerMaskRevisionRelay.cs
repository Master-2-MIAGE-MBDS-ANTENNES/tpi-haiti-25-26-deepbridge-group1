using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.ML;

/// <summary>
/// Relais vers <c>POST /segment/revision</c> du worker.
///
/// Le corps est réémis en multipart plutôt que bufferisé : un DICOM SEG de série
/// cervicale pèse 27 Mo, et le garder en mémoire pour le recopier ne servirait à rien.
/// </summary>
public class MlWorkerMaskRevisionRelay(HttpClient http, ILogger<MlWorkerMaskRevisionRelay> logger)
    : IMaskRevisionRelay
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public async Task<MaskRevisionDto> SubmitAsync(
        Guid analysisId,
        Guid patientId,
        string dicomPath,
        string modelVariant,
        string author,
        Stream segment,
        string fileName,
        CancellationToken ct = default)
    {
        using var content = new MultipartFormDataContent
        {
            { new StringContent(analysisId.ToString()), "analysis_id" },
            { new StringContent(patientId.ToString()), "patient_id" },
            { new StringContent(dicomPath), "dicom_path" },
            // Le worker remesure avec le variant demandé à l'origine : une révision doit
            // être comparable à l'analyse initiale, ce qui exige le même modèle.
            { new StringContent(modelVariant), "model_variant" },
            // L'auteur vient du jeton, JAMAIS du corps de la requête : une provenance que
            // l'appelant peut écrire lui-même ne prouve rien.
            { new StringContent(author), "author" },
            { new StreamContent(segment), "seg", fileName },
        };

        logger.LogInformation("Révision de masque envoyée au worker pour l'analyse {Id} par {Author}",
                              analysisId, author);
        var response = await http.PostAsync("/segment/revision", content, ct);

        if (!response.IsSuccessStatusCode)
        {
            var body = await response.Content.ReadAsStringAsync(ct);
            logger.LogError("Le worker a refusé la révision de {Id} : {Status} {Body}",
                            analysisId, (int)response.StatusCode, body);
            // Même règle que pour l'analyse : le motif du worker est une phrase, pas du
            // JSON, parce qu'il finit sous les yeux du médecin qui vient de corriger.
            throw new InvalidOperationException(MlWorkerAnalysisEngine.WorkerDetail(body)
                ?? $"Le worker d'analyse a répondu {(int)response.StatusCode}.");
        }

        return await response.Content.ReadFromJsonAsync<MaskRevisionDto>(JsonOptions, ct)
            ?? throw new InvalidOperationException("Le worker a renvoyé une révision vide.");
    }
}
