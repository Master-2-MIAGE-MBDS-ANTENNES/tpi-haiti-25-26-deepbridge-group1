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
    string? RecommendationRationale,
    string? LlmReport,
    string? ErrorMessage,
    string CreatedAt,
    string? CompletedAt,
    // Surgical record
    string? InterventionDate,
    string? SurgicalTechnique,
    bool? ShuntUsed,
    bool? Arteriography,
    bool? ReIntervention,
    bool? Anomaly,
    string? AnomalyNote,
    bool? NeurologicalComplication,
    bool? AitAvc,
    bool? CardiacComplication,
    bool? ComplicationAt30Days,
    string? SurgeryStartTime,
    string? SurgeryEndTime,
    int? ClampingDurationMinutes,
    bool? Hematoma,
    string? ProcedureCodes,
    string? SurgeryComments,
    // Ajoutés en dernier: record positionnel, toute insertion ailleurs décalerait FromEntity
    string ModelVariant,
    string? ModelRequested,
    string? ModelUsed,
    IReadOnlyList<string> Warnings,
    /// <summary>
    /// La série sur laquelle l'analyse a porté.
    ///
    /// Sans elle, la visionneuse ouvrait la PREMIÈRE série du catalogue au lieu de celle
    /// qui a été analysée : le masque affiché n'aurait alors correspondu à rien de ce
    /// qu'on voit. Le client l'a fournie en créant l'analyse ; la lui rendre ne divulgue
    /// rien de plus et lui évite de la retenir.
    /// </summary>
    string DicomPath)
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
        a.ErrorMessage,
        a.CreatedAt.ToString("O"),
        a.CompletedAt?.ToString("O"),
        a.InterventionDate?.ToString("yyyy-MM-dd"),
        a.SurgicalTechnique?.ToString(),
        a.ShuntUsed,
        a.Arteriography,
        a.ReIntervention,
        a.Anomaly,
        a.AnomalyNote,
        a.NeurologicalComplication,
        a.AitAvc,
        a.CardiacComplication,
        a.ComplicationAt30Days,
        a.SurgeryStartTime?.ToString("HH:mm"),
        a.SurgeryEndTime?.ToString("HH:mm"),
        a.ClampingDurationMinutes,
        a.Hematoma,
        a.ProcedureCodes,
        a.SurgeryComments,
        a.ModelVariant.ToString().ToLowerInvariant(),
        a.ModelRequested,
        a.ModelUsed,
        a.Warnings,
        a.DicomPath
    );
}

public record CreateAnalysisRequest(string PatientId, string DicomPath, string ModelVariant = "base");
