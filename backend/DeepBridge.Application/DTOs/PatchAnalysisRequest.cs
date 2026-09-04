namespace DeepBridge.Application.DTOs;

public record PatchStenosisRequest(
    double? DStenosis,
    double? DDistal,
    double? DBulb,
    int? NascetPercent,
    int? EcstPercent,
    string? Severity);

public record PatchAnalysisRequest(
    PatchStenosisRequest? RightCarotid,
    PatchStenosisRequest? LeftCarotid,
    string? Recommendation,
    string? RecommendationRationale);
