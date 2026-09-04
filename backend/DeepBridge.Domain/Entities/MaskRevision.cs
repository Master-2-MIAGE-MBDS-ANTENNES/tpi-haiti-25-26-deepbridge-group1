namespace DeepBridge.Domain.Entities;

public class MaskRevision
{
    public Guid     Id             { get; private set; }
    public Guid     AnalysisId     { get; private set; }
    public int      RevisionNumber { get; private set; }
    public string   FileName       { get; private set; } = string.Empty;
    public string   Author         { get; private set; } = string.Empty;
    public DateTime CreatedAt      { get; private set; }
    public string   MeasurementsJson { get; private set; } = "{}";

    private MaskRevision() { }

    public static MaskRevision Create(
        Guid analysisId, int revisionNumber, string fileName, string author, string measurementsJson) =>
        new()
        {
            Id               = Guid.NewGuid(),
            AnalysisId       = analysisId,
            RevisionNumber   = revisionNumber,
            FileName         = fileName,
            Author           = author,
            CreatedAt        = DateTime.UtcNow,
            MeasurementsJson = measurementsJson,
        };
}
