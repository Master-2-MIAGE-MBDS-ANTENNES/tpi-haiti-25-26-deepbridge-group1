using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Application.DTOs;

public record AnalysisEngineResult(
    StenosisResult? RightCarotid,
    StenosisResult? LeftCarotid,
    double SuccessProbability,
    double ComplicationRisk,
    string Recommendation,
    string RecommendationRationale,
    string LlmReport);
