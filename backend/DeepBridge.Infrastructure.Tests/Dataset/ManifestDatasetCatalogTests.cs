using DeepBridge.Application.Options;
using DeepBridge.Infrastructure.Dataset;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using Xunit;

namespace DeepBridge.Infrastructure.Tests.Dataset;

public class ManifestDatasetCatalogTests : IDisposable
{
    private readonly string _tmpDir = Path.Combine(Path.GetTempPath(), $"catalog_test_{Guid.NewGuid():N}");
    private readonly string _uploadDir;

    private ManifestDatasetCatalog Sut() =>
        new(Options.Create(new DatasetOptions { Root = _tmpDir }),
            Options.Create(new StorageOptions
            {
                DicomBasePath   = _uploadDir,
                OutputsBasePath = Path.Combine(_tmpDir, "outputs"),
                BackupsBasePath = Path.Combine(_tmpDir, "backups"),
            }),
            NullLogger<ManifestDatasetCatalog>.Instance);

    public ManifestDatasetCatalogTests()
    {
        _uploadDir = Path.Combine(_tmpDir, "uploads", "dicom");
        Directory.CreateDirectory(Path.Combine(_tmpDir, "scan"));
        Directory.CreateDirectory(_uploadDir);
    }

    public void Dispose() => Directory.Delete(_tmpDir, recursive: true);

    // ── ResolveSlicePath — sécurité ──────────────────────────────────────────

    [Theory]
    [InlineData("../../../etc/passwd")]
    [InlineData("scan/../../etc/passwd")]
    [InlineData("scan/study/../../../../../../etc/passwd.dcm")]
    public void ResolveSlicePath_PathTraversal_ReturnsNull(string path)
    {
        var result = Sut().ResolveSlicePath(path);
        Assert.Null(result);
    }

    [Fact]
    public void ResolveSlicePath_UnknownRoot_ReturnsNull()
    {
        var result = Sut().ResolveSlicePath("unknown_root/study/uid/slice.dcm");
        Assert.Null(result);
    }

    [Fact]
    public void ResolveSlicePath_NonDcmExtension_ReturnsNull()
    {
        // Même si le fichier existait, l'extension n'est pas .dcm
        var result = Sut().ResolveSlicePath("scan/study/uid/file.txt");
        Assert.Null(result);
    }

    [Fact]
    public void ResolveSlicePath_FileDoesNotExist_ReturnsNull()
    {
        var result = Sut().ResolveSlicePath("scan/study/uid/nonexistent.dcm");
        Assert.Null(result);
    }

    [Fact]
    public void ResolveSlicePath_ValidFile_ReturnsAbsolutePath()
    {
        // Créer un fichier dans la bonne arborescence
        var studyDir = Path.Combine(_tmpDir, "scan", "study1", "series1");
        Directory.CreateDirectory(studyDir);
        var filePath = Path.Combine(studyDir, "slice.dcm");
        File.WriteAllBytes(filePath, [0x44, 0x43, 0x4D]); // contenu fictif

        var result = Sut().ResolveSlicePath("scan/study1/series1/slice.dcm");
        Assert.NotNull(result);
        Assert.Equal(filePath, result);
    }

    // ── ListSeriesAsync — manifeste ──────────────────────────────────────────

    [Fact]
    public async Task ListSeriesAsync_NoManifest_ReturnsEmpty()
    {
        var result = await Sut().ListSeriesAsync();
        Assert.Empty(result);
    }

    [Fact]
    public async Task ListSeriesAsync_ManifestWithOneTsaSeries_ReturnsOneSeries()
    {
        // Créer le répertoire de la série
        var seriesDir = Path.Combine(_tmpDir, "scan", "study1", "series1");
        Directory.CreateDirectory(seriesDir);

        // Créer le manifest.csv avec une série TSA
        var manifest = Path.Combine(_tmpDir, "manifest.csv");
        await File.WriteAllTextAsync(manifest,
            "study_folder,series_uid,series_description,study_date,is_tsa,n_slices\n" +
            "study1,series1,CTA Carotides,20231015,True,128\n");

        var result = await Sut().ListSeriesAsync();
        Assert.Single(result);
        Assert.Contains("CHU Nice", result[0].Label);
    }

    [Fact]
    public async Task ListSeriesAsync_NonTsaSeries_IsExcluded()
    {
        var seriesDir = Path.Combine(_tmpDir, "scan", "study1", "series1");
        Directory.CreateDirectory(seriesDir);

        var manifest = Path.Combine(_tmpDir, "manifest.csv");
        await File.WriteAllTextAsync(manifest,
            "study_folder,series_uid,series_description,study_date,is_tsa,n_slices\n" +
            "study1,series1,Topogramme,20231015,False,10\n");

        var result = await Sut().ListSeriesAsync();
        Assert.Empty(result);
    }
}
