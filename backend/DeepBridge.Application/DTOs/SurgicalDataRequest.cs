using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.DTOs;

public record SurgicalDataRequest(
    string? InterventionDate,          // "yyyy-MM-dd" or null
    string? SurgicalTechnique,         // "patch" | "eversion" | null
    bool? ShuntUsed,
    bool? Arteriography,
    bool? ReIntervention,
    bool? Anomaly,
    string? AnomalyNote,
    bool? NeurologicalComplication,
    bool? AitAvc,
    bool? CardiacComplication,
    bool? ComplicationAt30Days,
    string? SurgeryStartTime,          // "HH:mm" or null
    string? SurgeryEndTime,            // "HH:mm" or null
    int? ClampingDurationMinutes,
    bool? Hematoma,
    string? ProcedureCodes,
    string? SurgeryComments);
