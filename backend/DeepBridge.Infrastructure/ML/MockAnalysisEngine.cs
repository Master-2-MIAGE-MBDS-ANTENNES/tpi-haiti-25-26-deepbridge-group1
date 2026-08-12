using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Infrastructure.ML;

public class MockAnalysisEngine : IAnalysisEngine
{
    public async Task<AnalysisEngineResult> AnalyzeAsync(Guid analysisId, string dicomPath, CancellationToken ct = default)
    {
        await Task.Delay(TimeSpan.FromSeconds(8), ct);

        return new AnalysisEngineResult(
            RightCarotid: new StenosisResult(2.1, 5.2, 6.1, 59, 69, "moderate"),
            LeftCarotid: new StenosisResult(3.9, 5.1, 6.0, 22, 35, "mild"),
            SuccessProbability: 0.84,
            ComplicationRisk: 0.05,
            Recommendation: "surgery",
            RecommendationRationale: "Sténose modérée, chirurgie recommandée.",
            LlmReport: "## Rapport\n\nSténose modérée détectée. Chirurgie recommandée.");
    }
}
