namespace DeepBridge.Application.Ports;

/// <summary>
/// Stockage des fichiers DICOM. La valeur retournée par <see cref="SaveDicomAsync"/> est une
/// référence opaque que seul l'adaptateur sait interpréter (chemin disque aujourd'hui, clé
/// d'objet si l'on passe un jour à un stockage S3) — ne pas la traiter comme un chemin.
/// </summary>
public interface IFileStorageService
{
    Task<string> SaveDicomAsync(Guid patientId, Stream fileStream, string fileName, CancellationToken ct = default);

    /// <summary>
    /// Dépose un lot de coupes dans UN MÊME dossier et rend sa référence.
    ///
    /// Une analyse porte sur un répertoire de série, pas sur un fichier : c'est le contrat
    /// partagé avec le worker (`series_exists=os.path.isdir`). Un dépôt qui rend un chemin
    /// de fichier n'est donc pas utilisable par `POST /analysis`.
    ///
    /// <paramref name="seriesRef"/> permet d'ajouter au même dossier sur plusieurs
    /// requêtes — une série fait couramment plus de mille coupes, envoyées par lots.
    /// Passer <c>null</c> ouvre un nouveau dossier.
    ///
    /// Le regroupement est celui du DÉPÔT, pas une lecture des en-têtes : le backend ne
    /// sait pas lire du DICOM. Si l'utilisateur mélange deux séries, le worker le refusera
    /// — `load_series` exige un `SeriesInstanceUID` unique par dossier. Refuser plus tard
    /// mais franchement vaut mieux que deviner ici.
    /// </summary>
    Task<string> SaveDicomSeriesAsync(Guid patientId, string? seriesRef,
                                      IEnumerable<(Stream Content, string FileName)> files,
                                      CancellationToken ct = default);

    Task<Stream> GetDicomAsync(string storageRef, CancellationToken ct = default);

    Task<bool> ExistsAsync(string storageRef, CancellationToken ct = default);

    Task DeletePatientDicomAsync(Guid patientId, CancellationToken ct = default);
    Task DeleteAnalysisOutputsAsync(Guid analysisId, CancellationToken ct = default);

    /// <summary>
    /// Sauvegarde une copie de la révision dans le répertoire de backup.
    /// Appelé après chaque <c>POST /analysis/{id}/outputs/revision</c> réussi.
    /// Le contenu est lu depuis le buffer de l'upload — indépendant du volume outputs.
    /// </summary>
    Task BackupRevisionAsync(Guid patientId, Guid analysisId, int revisionNumber,
                             Stream content, string fileName, CancellationToken ct = default);
}
