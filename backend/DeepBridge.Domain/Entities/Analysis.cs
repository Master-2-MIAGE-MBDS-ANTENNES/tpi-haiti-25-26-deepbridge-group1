using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Domain.Entities;

public class Analysis
{
    public Guid Id { get; private set; }
    public Guid PatientId { get; private set; }
    public AnalysisStatus Status { get; private set; }
    public string DicomPath { get; private set; } = string.Empty;
    public StenosisResult? RightCarotid { get; private set; }
    public StenosisResult? LeftCarotid { get; private set; }
    public double? SuccessProbability { get; private set; }
    public double? ComplicationRisk { get; private set; }
    public string? Recommendation { get; private set; }
    public string RecommendationRationale { get; private set; } = string.Empty;
    public string LlmReport { get; private set; } = string.Empty;
    public DateTime CreatedAt { get; private set; }
    public DateTime? CompletedAt { get; private set; }

    private Analysis() { }

    public static Analysis Create(Guid patientId, string dicomPath)
    {
        return new Analysis
        {
            Id = Guid.NewGuid(),
            PatientId = patientId,
            DicomPath = dicomPath,
            Status = AnalysisStatus.Pending,
            CreatedAt = DateTime.UtcNow
        };
    }

    public void MarkRunning() => Status = AnalysisStatus.Running;

    public void Complete(
        StenosisResult? rightCarotid,
        StenosisResult? leftCarotid,
        double successProbability,
        double complicationRisk,
        string recommendation,
        string recommendationRationale,
        string llmReport)
    {
        Status = AnalysisStatus.Completed;
        RightCarotid = rightCarotid;
        LeftCarotid = leftCarotid;
        SuccessProbability = successProbability;
        ComplicationRisk = complicationRisk;
        Recommendation = recommendation;
        RecommendationRationale = recommendationRationale;
        LlmReport = llmReport;
        CompletedAt = DateTime.UtcNow;
    }

    public void Fail()
    {
        Status = AnalysisStatus.Failed;
        CompletedAt = DateTime.UtcNow;
    }
}
