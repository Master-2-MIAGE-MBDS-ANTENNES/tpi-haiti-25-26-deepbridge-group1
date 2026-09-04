namespace DeepBridge.Application.DTOs;

public record StenosisComparisonDto(
    int? BaseNascetPercent,
    int? FinetunedNascetPercent,
    int? DeltaNascet,
    string? BaseSeverity,
    string? FinetunedSeverity,
    bool SeverityDiffers);

public record AnalysisComparisonDto(
    string BaseAnalysisId,
    string FinetunedAnalysisId,
    string PatientId,
    StenosisComparisonDto? RightCarotid,
    StenosisComparisonDto? LeftCarotid,
    string? BaseRecommendation,
    string? FinetunedRecommendation,
    bool RecommendationDiffers,
    double? BaseSuccessProbability,
    double? FinetunedSuccessProbability);
