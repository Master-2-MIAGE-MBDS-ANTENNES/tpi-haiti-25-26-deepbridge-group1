using DeepBridge.Domain.Enums;
using DeepBridge.Domain.Events;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Domain.Entities;

public class Analysis
{
    public Guid Id { get; private set; }
    public Guid PatientId { get; private set; }
    public AnalysisStatus Status { get; private set; }
    public string DicomPath { get; private set; } = string.Empty;
    public ModelVariant ModelVariant { get; private set; }

    // ML output
    public StenosisResult? RightCarotid { get; private set; }
    public StenosisResult? LeftCarotid { get; private set; }
    public double? SuccessProbability { get; private set; }
    public double? ComplicationRisk { get; private set; }
    public string? Recommendation { get; private set; }
    public string? RecommendationRationale { get; private set; }
    public string? LlmReport { get; private set; }
    public string? ErrorMessage { get; private set; }

    // Ce que le moteur a RÉELLEMENT fait, par opposition à ce qu'on lui a demandé.
    // `ModelUsed` différent de `ModelRequested` signale un repli ; `Warnings` en donne la
    // raison. Sans ces trois champs, une analyse servie par un bouchon est indiscernable
    // d'une mesure.
    public string? ModelRequested { get; private set; }
    public string? ModelUsed { get; private set; }
    public List<string> Warnings { get; private set; } = [];

    // Surgical record (from CHU Nice dataset)
    public DateOnly? InterventionDate { get; private set; }
    public SurgicalTechnique? SurgicalTechnique { get; private set; }
    public bool? ShuntUsed { get; private set; }
    public bool? Arteriography { get; private set; }
    public bool? ReIntervention { get; private set; }
    public bool? Anomaly { get; private set; }
    public string? AnomalyNote { get; private set; }
    public bool? NeurologicalComplication { get; private set; }
    public bool? AitAvc { get; private set; }
    public bool? CardiacComplication { get; private set; }
    public bool? ComplicationAt30Days { get; private set; }
    public TimeOnly? SurgeryStartTime { get; private set; }
    public TimeOnly? SurgeryEndTime { get; private set; }
    public int? ClampingDurationMinutes { get; private set; }
    public bool? Hematoma { get; private set; }
    public string? ProcedureCodes { get; private set; }
    public string? SurgeryComments { get; private set; }

    public DateTime CreatedAt { get; private set; }
    public DateTime? CompletedAt { get; private set; }
    public DateTime? DeletedAt { get; private set; }

    private readonly List<IDomainEvent> _domainEvents = [];
    public IReadOnlyList<IDomainEvent> DomainEvents => _domainEvents.AsReadOnly();
    public void ClearDomainEvents() => _domainEvents.Clear();

    private Analysis() { }

    public static Analysis Create(Guid patientId, string dicomPath, ModelVariant modelVariant = ModelVariant.Base)
    {
        return new Analysis
        {
            Id = Guid.NewGuid(),
            PatientId = patientId,
            DicomPath = dicomPath,
            ModelVariant = modelVariant,
            Status = AnalysisStatus.Pending,
            CreatedAt = DateTime.UtcNow
        };
    }

    public void MarkRunning() => Status = AnalysisStatus.Running;

    public void MarkPending()
    {
        Status = AnalysisStatus.Pending;
        ErrorMessage = null;
    }

    public void Complete(
        StenosisResult? rightCarotid,
        StenosisResult? leftCarotid,
        double successProbability,
        double complicationRisk,
        string recommendation,
        string recommendationRationale,
        string llmReport,
        string? modelRequested = null,
        string? modelUsed = null,
        IReadOnlyList<string>? warnings = null)
    {
        Status = AnalysisStatus.Completed;
        RightCarotid = rightCarotid;
        LeftCarotid = leftCarotid;
        SuccessProbability = successProbability;
        ComplicationRisk = complicationRisk;
        Recommendation = recommendation;
        RecommendationRationale = recommendationRationale;
        LlmReport = llmReport;
        ModelRequested = modelRequested;
        ModelUsed = modelUsed;
        Warnings = warnings is null ? [] : [.. warnings];
        CompletedAt = DateTime.UtcNow;
        _domainEvents.Add(new AnalysisCompletedEvent(Id, PatientId, CompletedAt.Value));
    }

    public void SetSurgicalData(
        DateOnly? interventionDate,
        SurgicalTechnique? surgicalTechnique,
        bool? shuntUsed,
        bool? arteriography,
        bool? reIntervention,
        bool? anomaly,
        string? anomalyNote,
        bool? neurologicalComplication,
        bool? aitAvc,
        bool? cardiacComplication,
        bool? complicationAt30Days,
        TimeOnly? surgeryStartTime,
        TimeOnly? surgeryEndTime,
        int? clampingDurationMinutes,
        bool? hematoma,
        string? procedureCodes,
        string? surgeryComments)
    {
        InterventionDate = interventionDate;
        SurgicalTechnique = surgicalTechnique;
        ShuntUsed = shuntUsed;
        Arteriography = arteriography;
        ReIntervention = reIntervention;
        Anomaly = anomaly;
        AnomalyNote = anomalyNote;
        NeurologicalComplication = neurologicalComplication;
        AitAvc = aitAvc;
        CardiacComplication = cardiacComplication;
        ComplicationAt30Days = complicationAt30Days;
        SurgeryStartTime = surgeryStartTime;
        SurgeryEndTime = surgeryEndTime;
        ClampingDurationMinutes = clampingDurationMinutes;
        Hematoma = hematoma;
        ProcedureCodes = procedureCodes;
        SurgeryComments = surgeryComments;
    }

    public void PatchResults(
        StenosisResult? rightCarotid,
        StenosisResult? leftCarotid,
        string? recommendation,
        string? recommendationRationale)
    {
        if (rightCarotid is not null)              RightCarotid              = rightCarotid;
        if (leftCarotid is not null)               LeftCarotid               = leftCarotid;
        if (recommendation is not null)            Recommendation            = recommendation;
        if (recommendationRationale is not null)   RecommendationRationale   = recommendationRationale;
    }

    public void Fail(string? errorMessage = null)
    {
        Status = AnalysisStatus.Failed;
        ErrorMessage = errorMessage;
        CompletedAt = DateTime.UtcNow;
    }

    public void SoftDelete() => DeletedAt = DateTime.UtcNow;
}
