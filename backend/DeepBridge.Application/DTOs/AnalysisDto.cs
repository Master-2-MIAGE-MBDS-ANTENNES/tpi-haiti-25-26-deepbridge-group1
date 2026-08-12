using DeepBridge.Domain.Entities;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Application.DTOs;

public record StenosisResultDto(
    double DStenosis,
    double DDistal,
    double DBulb,
    int NascetPercent,
    int EcstPercent,
    string Severity)
{
    public static StenosisResultDto? FromValueObject(StenosisResult? r) =>
        r is null ? null : new(r.DStenosis, r.DDistal, r.DBulb, r.NascetPercent, r.EcstPercent, r.Severity);
}

public record AnalysisDto(
    string Id,
    string PatientId,
    string Status,
    StenosisResultDto? RightCarotid,
    StenosisResultDto? LeftCarotid,
    double? SuccessProbability,
    double? ComplicationRisk,
    string? Recommendation,
    string RecommendationRationale,
    string LlmReport,
    string CreatedAt,
    string? CompletedAt)
{
    public static AnalysisDto FromEntity(Analysis a) => new(
        a.Id.ToString(),
        a.PatientId.ToString(),
        a.Status.ToString().ToLowerInvariant(),
        StenosisResultDto.FromValueObject(a.RightCarotid),
        StenosisResultDto.FromValueObject(a.LeftCarotid),
        a.SuccessProbability,
        a.ComplicationRisk,
        a.Recommendation,
        a.RecommendationRationale,
        a.LlmReport,
        a.CreatedAt.ToString("O"),
        a.CompletedAt?.ToString("O")
    );
}

public record CreateAnalysisRequest(string PatientId, string DicomPath);
