namespace DeepBridge.Application.Ports;

/// <summary>
/// Stockage des fichiers DICOM. La valeur retournée par <see cref="SaveDicomAsync"/> est une
/// référence opaque que seul l'adaptateur sait interpréter (chemin disque aujourd'hui, clé
/// d'objet si l'on passe un jour à un stockage S3) — ne pas la traiter comme un chemin.
/// </summary>
public interface IFileStorageService
{
    Task<string> SaveDicomAsync(Guid patientId, Stream fileStream, string fileName, CancellationToken ct = default);

    Task<Stream> GetDicomAsync(string storageRef, CancellationToken ct = default);

    Task<bool> ExistsAsync(string storageRef, CancellationToken ct = default);
}
