using DeepBridge.Application.Ports;
using Microsoft.Extensions.Configuration;

namespace DeepBridge.Infrastructure.Storage;

public class LocalFileStorageService(IConfiguration config) : IFileStorageService
{
    public async Task<string> SaveDicomAsync(Guid patientId, Stream fileStream, string fileName, CancellationToken ct = default)
    {
        var basePath = config["Storage:DicomBasePath"] ?? Path.Combine(AppContext.BaseDirectory, "uploads", "dicom");
        var patientDir = Path.Combine(basePath, patientId.ToString());
        Directory.CreateDirectory(patientDir);

        var safeFileName = Path.GetFileName(fileName);
        var filePath = Path.Combine(patientDir, $"{Guid.NewGuid()}_{safeFileName}");

        await using var fs = File.Create(filePath);
        await fileStream.CopyToAsync(fs, ct);

        return filePath;
    }

    public async Task<string> SaveDicomSeriesAsync(Guid patientId, string? seriesRef,
                                                   IEnumerable<(Stream Content, string FileName)> files,
                                                   CancellationToken ct = default)
    {
        var basePath = config["Storage:DicomBasePath"] ?? Path.Combine(AppContext.BaseDirectory, "uploads", "dicom");
        var patientDir = Path.Combine(basePath, patientId.ToString());

        // `seriesRef` est rendu par un appel précédent : on n'accepte donc que ce qu'on a
        // produit — un nom de dossier, jamais un chemin. Sans cette vérification, un client
        // pourrait écrire où il veut sous /data/uploads.
        var folder = seriesRef is null
            ? $"serie_{DateTime.UtcNow:yyyyMMddHHmmss}_{Guid.NewGuid():N}"[..40]
            : Path.GetFileName(seriesRef);
        if (string.IsNullOrWhiteSpace(folder) || folder.Contains("..", StringComparison.Ordinal))
            throw new ArgumentException("Référence de série invalide", nameof(seriesRef));

        var seriesDir = Path.Combine(patientDir, folder);
        Directory.CreateDirectory(seriesDir);

        foreach (var (content, fileName) in files)
        {
            var safeName = Path.GetFileName(fileName);
            await using var fs = File.Create(Path.Combine(seriesDir, safeName));
            await content.CopyToAsync(fs, ct);
        }

        return seriesDir;
    }

    // Ici la référence de stockage est un chemin disque — spécifique à cet adaptateur
    public Task<Stream> GetDicomAsync(string storageRef, CancellationToken ct = default)
        => Task.FromResult<Stream>(File.OpenRead(storageRef));

    // Un `dicom_path` désigne un RÉPERTOIRE de série, pas un fichier — c'est le contrat
    // partagé avec le worker (`series_exists=os.path.isdir`), voir data/README.md. Avec le
    // seul File.Exists, tout POST /analysis sur une série du corpus repartait en 404.
    // Le cas fichier reste accepté : un upload unitaire en produit encore.
    public Task<bool> ExistsAsync(string storageRef, CancellationToken ct = default)
        => Task.FromResult(File.Exists(storageRef) || Directory.Exists(storageRef));

    public Task DeletePatientDicomAsync(Guid patientId, CancellationToken ct = default)
    {
        var basePath = config["Storage:DicomBasePath"] ?? Path.Combine(AppContext.BaseDirectory, "uploads", "dicom");
        var patientDir = Path.Combine(basePath, patientId.ToString());
        if (Directory.Exists(patientDir))
            Directory.Delete(patientDir, recursive: true);
        return Task.CompletedTask;
    }

    public Task DeleteAnalysisOutputsAsync(Guid analysisId, CancellationToken ct = default)
    {
        var basePath = config["Storage:OutputsBasePath"] ?? "/data/outputs";
        var outputDir = Path.Combine(basePath, analysisId.ToString());
        if (Directory.Exists(outputDir))
            Directory.Delete(outputDir, recursive: true);
        return Task.CompletedTask;
    }
}
