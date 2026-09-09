using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Options;
using SharpCompress.Archives;
using SharpCompress.Common;

namespace DeepBridge.Infrastructure.Storage;

public class LocalFileStorageService(IOptions<StorageOptions> options) : IFileStorageService
{
    private string DicomBase    => options.Value.DicomBasePath;
    private string OutputsBase  => options.Value.OutputsBasePath;
    private string BackupsBase  => options.Value.BackupsBasePath;

    private static readonly HashSet<string> ArchiveExtensions =
        new(StringComparer.OrdinalIgnoreCase) { ".zip", ".tar", ".gz", ".cab" };

    private static bool IsArchive(string fileName)
        => ArchiveExtensions.Contains(Path.GetExtension(fileName));

    // SharpCompress exige un stream cherchable pour CAB et ZIP.
    // On bufferise entièrement en mémoire — les archives DICOM dépassent rarement 200 Mo.
    private static async Task ExtractArchiveToDirectoryAsync(
        Stream content, string targetDir, CancellationToken ct)
    {
        using var ms = new MemoryStream();
        await content.CopyToAsync(ms, ct);
        ms.Position = 0;

        using var archive = ArchiveFactory.OpenArchive(ms, null);
        foreach (var entry in archive.Entries.Where(e => !e.IsDirectory))
        {
            // On garde uniquement le nom de fichier — jamais le chemin interne de l'archive
            // (protection contre le path traversal via "../../etc/passwd" dans un .cab).
            var safeName = Path.GetFileName(entry.Key ?? Guid.NewGuid().ToString("N"));
            if (string.IsNullOrWhiteSpace(safeName)) continue;

            var destPath = Path.Combine(targetDir, safeName);
            using var entryStream = entry.OpenEntryStream();
            await using var fs = File.Create(destPath);
            await entryStream.CopyToAsync(fs, ct);
        }
    }

    public async Task<string> SaveDicomAsync(Guid patientId, Stream fileStream, string fileName, CancellationToken ct = default)
    {
        var basePath = DicomBase;
        var patientDir = Path.Combine(basePath, patientId.ToString());
        Directory.CreateDirectory(patientDir);

        // Quota: nombre de fichiers par patient
        var existingCount = Directory.EnumerateFiles(patientDir, "*", SearchOption.AllDirectories).Count();
        if (existingCount >= options.Value.MaxFilesPerPatient)
            throw new InvalidOperationException(
                $"Quota atteint : ce patient a déjà {existingCount} fichiers DICOM.");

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
        var patientDir = Path.Combine(DicomBase, patientId.ToString());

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

        var fileList = files.ToList();
        var existingCount = Directory.EnumerateFiles(patientDir, "*", SearchOption.AllDirectories).Count();
        var incomingCount = fileList.Count;
        if (existingCount + incomingCount > options.Value.MaxFilesPerPatient)
            throw new InvalidOperationException(
                $"Quota atteint : ce patient dépasserait la limite de {options.Value.MaxFilesPerPatient} fichiers.");

        foreach (var (content, fileName) in fileList)
        {
            if (IsArchive(fileName))
            {
                await ExtractArchiveToDirectoryAsync(content, seriesDir, ct);
            }
            else
            {
                var safeName = Path.GetFileName(fileName);
                await using var fs = File.Create(Path.Combine(seriesDir, safeName));
                await content.CopyToAsync(fs, ct);
            }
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
        var patientDir = Path.Combine(DicomBase, patientId.ToString());
        if (Directory.Exists(patientDir))
            Directory.Delete(patientDir, recursive: true);
        return Task.CompletedTask;
    }

    public Task DeleteAnalysisOutputsAsync(Guid analysisId, CancellationToken ct = default)
    {
        var outputDir = Path.Combine(OutputsBase, analysisId.ToString());
        if (Directory.Exists(outputDir))
            Directory.Delete(outputDir, recursive: true);
        return Task.CompletedTask;
    }

    public async Task BackupRevisionAsync(Guid patientId, Guid analysisId, int revisionNumber,
                                          Stream content, string fileName, CancellationToken ct = default)
    {
        var backupDir = Path.Combine(BackupsBase, patientId.ToString(), analysisId.ToString());
        Directory.CreateDirectory(backupDir);
        var safeName = $"rev{revisionNumber}_{Path.GetFileName(fileName)}";
        await using var fs = File.Create(Path.Combine(backupDir, safeName));
        await content.CopyToAsync(fs, ct);
    }
}
