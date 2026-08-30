using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.ML;

public class MlWorkerAnalysisEngine : IAnalysisEngine
{
    private readonly HttpClient _http;
    private readonly ILogger<MlWorkerAnalysisEngine> _logger;

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public MlWorkerAnalysisEngine(HttpClient http, ILogger<MlWorkerAnalysisEngine> logger)
    {
        _http = http;
        _logger = logger;
    }

    public async Task<AnalysisEngineResult> AnalyzeAsync(
        Guid analysisId,
        Guid patientId,
        string dicomPath,
        ModelVariant modelVariant,
        CancellationToken ct = default)
    {
        var variant = modelVariant == ModelVariant.FineTuned ? "finetuned" : "base";

        _logger.LogInformation(
            "Envoi analyse {AnalysisId} au ML Worker (modèle={Variant}, path={Path})",
            analysisId, variant, dicomPath);

        var request = new MlAnalyzeRequest(
            AnalysisId: analysisId.ToString(),
            DicomPath: dicomPath,
            ModelVariant: variant,
            PatientId: patientId.ToString());

        var response = await _http.PostAsJsonAsync("/analyze", request, JsonOptions, ct);

        if (!response.IsSuccessStatusCode)
        {
            var body = await response.Content.ReadAsStringAsync(ct);
            _logger.LogError(
                "ML Worker a retourné {StatusCode} pour {AnalysisId}: {Body}",
                (int)response.StatusCode, analysisId, body);
            // Le message part en base via `Fail(ex.Message)` et finit SOUS LES YEUX d'un
            // médecin. Le worker met déjà une phrase lisible dans `detail` ; l'enrober de
            // `ML Worker error 422: {"detail":"…"}` lui ferait lire du JSON.
            throw new InvalidOperationException(WorkerDetail(body)
                ?? $"Le worker d'analyse a répondu {(int)response.StatusCode}.");
        }

        var result = await response.Content.ReadFromJsonAsync<MlAnalysisResult>(JsonOptions, ct)
            ?? throw new InvalidOperationException("ML Worker a renvoyé une réponse vide.");

        foreach (var warning in result.Warnings)
            _logger.LogWarning("ML Worker [{AnalysisId}]: {Warning}", analysisId, warning);

        return new AnalysisEngineResult(
            RightCarotid: MapStenosis(result.RightCarotid),
            LeftCarotid: MapStenosis(result.LeftCarotid),
            SuccessProbability: result.SuccessProbability,
            ComplicationRisk: result.ComplicationRisk,
            Recommendation: result.Recommendation,
            RecommendationRationale: result.RecommendationRationale,
            LlmReport: result.LlmReport,
            ModelRequested: result.ModelRequested,
            ModelUsed: result.ModelUsed,
            Warnings: result.Warnings);
    }

    private static StenosisResult? MapStenosis(MlStenosisResult? r) =>
        r is null ? null : new StenosisResult(
            r.DStenosis, r.DDistal, r.DBulb,
            r.NascetPercent, r.EcstPercent, r.Severity);

    // ── DTOs internes — miroir du contrat Python (snake_case) ─────────────────

    /// <summary>
    /// La phrase du champ `detail` d'une erreur FastAPI, ou <c>null</c> si le corps n'a pas
    /// cette forme — un worker qui tombe en panne peut renvoyer du HTML, et il ne faut pas
    /// que cette lecture-là devienne à son tour une cause d'échec.
    /// </summary>
    internal static string? WorkerDetail(string body)
    {
        try
        {
            using var document = JsonDocument.Parse(body);
            return document.RootElement.TryGetProperty("detail", out var detail)
                   && detail.ValueKind == JsonValueKind.String
                ? detail.GetString()
                : null;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private record MlAnalyzeRequest(string AnalysisId, string DicomPath, string ModelVariant,
                                    string PatientId);

    private record MlAnalysisResult(
        string ModelRequested,
        string ModelUsed,
        List<string> Warnings,
        MlStenosisResult? RightCarotid,
        MlStenosisResult? LeftCarotid,
        double SuccessProbability,
        double ComplicationRisk,
        string Recommendation,
        string RecommendationRationale,
        string LlmReport);

    private record MlStenosisResult(
        double DStenosis,
        double DDistal,
        double DBulb,
        int NascetPercent,
        int EcstPercent,
        string Severity);
}
