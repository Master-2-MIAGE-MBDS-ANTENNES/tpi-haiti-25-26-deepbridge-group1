namespace DeepBridge.Application.Ports;

public record ArtifactInfo(string Name, string Kind, long Bytes);

public interface IAnalysisOutputRepository
{
    bool OutputExists(Guid patientId, Guid analysisId);
    IReadOnlyList<ArtifactInfo> GetArtifacts(Guid patientId, Guid analysisId);
    string? GetArtifactPath(Guid patientId, Guid analysisId, string fileName);
}
