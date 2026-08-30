using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Infrastructure.ML;

/// <summary>
/// Bouchon en attendant l'adaptateur HTTP vers le worker ML Python.
/// Les deux variantes renvoient des mesures DIFFÉRENTES à dessein : si elles étaient
/// identiques, la vue comparée base / finetuné serait invérifiable.
/// </summary>
public class MockAnalysisEngine : IAnalysisEngine
{
    public async Task<AnalysisEngineResult> AnalyzeAsync(
        Guid analysisId,
        Guid patientId,
        string dicomPath,
        ModelVariant modelVariant,
        CancellationToken ct = default)
    {
        await Task.Delay(TimeSpan.FromSeconds(8), ct);

        // Le modèle finetuné "détecte" une sténose plus serrée : décalage suffisant pour
        // faire basculer la droite de moderate à severe et exercer les seuils de l'UI.
        var isFineTuned = modelVariant == ModelVariant.FineTuned;

        var right = isFineTuned
            ? new StenosisResult(1.6, 5.2, 6.1, 69, 74, "severe")
            : new StenosisResult(2.1, 5.2, 6.1, 60, 66, "moderate");

        var left = isFineTuned
            ? new StenosisResult(3.6, 5.1, 6.0, 29, 40, "mild")
            : new StenosisResult(3.9, 5.1, 6.0, 24, 35, "mild");

        var label = isFineTuned ? "finetuné CHU Nice" : "de base";

        return new AnalysisEngineResult(
            RightCarotid: right,
            LeftCarotid: left,
            SuccessProbability: isFineTuned ? 0.81 : 0.84,
            ComplicationRisk: isFineTuned ? 0.07 : 0.05,
            Recommendation: "surgery",
            RecommendationRationale:
                $"Sténose {right.Severity} à {right.NascetPercent}% (NASCET) sur la carotide droite, "
                + $"chirurgie recommandée. Modèle {label}.",
            ModelRequested: isFineTuned ? "finetuned" : "base",
            ModelUsed: isFineTuned ? "finetuned" : "base",
            Warnings: ["Moteur de démonstration : les diamètres ne proviennent pas du DICOM."],
            LlmReport:
                $"## Rapport\n\n- Carotide droite : {right.NascetPercent}% NASCET ({right.Severity})\n"
                + $"- Carotide gauche : {left.NascetPercent}% NASCET ({left.Severity})\n\n"
                + $"_Modèle {label} — résultats simulés, le DICOM n'est pas lu._");
    }
}
