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

    // Ici la référence de stockage est un chemin disque — spécifique à cet adaptateur
    public Task<Stream> GetDicomAsync(string storageRef, CancellationToken ct = default)
        => Task.FromResult<Stream>(File.OpenRead(storageRef));

    // Un `dicom_path` désigne un RÉPERTOIRE de série, pas un fichier — c'est le contrat
    // partagé avec le worker (`series_exists=os.path.isdir`), voir data/README.md. Avec le
    // seul File.Exists, tout POST /analysis sur une série du corpus repartait en 404.
    // Le cas fichier reste accepté : un upload unitaire en produit encore.
    public Task<bool> ExistsAsync(string storageRef, CancellationToken ct = default)
        => Task.FromResult(File.Exists(storageRef) || Directory.Exists(storageRef));
}
