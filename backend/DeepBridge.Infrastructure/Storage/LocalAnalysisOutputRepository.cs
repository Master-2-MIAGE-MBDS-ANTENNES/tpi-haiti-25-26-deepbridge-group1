using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Options;
using System.Text.RegularExpressions;

namespace DeepBridge.Infrastructure.Storage;

public partial class LocalAnalysisOutputRepository(IOptions<StorageOptions> options) : IAnalysisOutputRepository
{
    private string OutputDir(Guid patientId, Guid analysisId) =>
        Path.Combine(options.Value.OutputsBasePath, patientId.ToString(), "analyses", analysisId.ToString());

    public bool OutputExists(Guid patientId, Guid analysisId) =>
        Directory.Exists(OutputDir(patientId, analysisId));

    public IReadOnlyList<ArtifactInfo> GetArtifacts(Guid patientId, Guid analysisId)
    {
        var dir = OutputDir(patientId, analysisId);
        if (!Directory.Exists(dir)) return [];
        return [.. new DirectoryInfo(dir).EnumerateFiles()
            .Select(f => (File: f, Kind: KindOf(f.Name)))
            .Where(x => x.Kind is not null)
            .OrderBy(x => x.File.Name, StringComparer.Ordinal)
            .Select(x => new ArtifactInfo(x.File.Name, x.Kind!, x.File.Length))];
    }

    public string? GetArtifactPath(Guid patientId, Guid analysisId, string fileName)
    {
        var dir = OutputDir(patientId, analysisId);
        if (!Directory.Exists(dir)) return null;
        var artifacts = GetArtifacts(patientId, analysisId);
        var artifact = artifacts.FirstOrDefault(a => a.Name == fileName);
        if (artifact is null) return null;
        var path = Path.Combine(dir, artifact.Name);
        return File.Exists(path) ? path : null;
    }

    private static string? KindOf(string fileName) => fileName switch
    {
        "carotid_seg.dcm"                                                          => "dicom_seg",
        "mask_right.nii.gz" or "mask_left.nii.gz"                                 => "mask",
        "diameter_profile.json"                                                    => "profile",
        "report.md" or "report.html"                                               => "report",
        _ when PreviewName().IsMatch(fileName)            => "preview",
        _ when RevisionName().IsMatch(fileName)           => "revision",
        _ when RevisionProvenanceName().IsMatch(fileName) => "revision_provenance",
        _ => null,
    };

    [GeneratedRegex(@"^preview_[a-z]+\.png$")]
    private static partial Regex PreviewName();
    [GeneratedRegex(@"^carotid_seg\.rev[1-9][0-9]*\.dcm$")]
    private static partial Regex RevisionName();
    [GeneratedRegex(@"^carotid_seg\.rev[1-9][0-9]*\.json$")]
    private static partial Regex RevisionProvenanceName();
}
