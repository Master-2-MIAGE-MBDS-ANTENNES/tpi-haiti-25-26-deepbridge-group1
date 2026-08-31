using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

/// <summary>
/// Le corpus, vu par l'application : quelles séries existent, dans quel ordre s'empilent
/// leurs coupes, et où lire un fichier.
///
/// DEUX racines, et la distinction compte. Le corpus CHU vit sous `/data/dataset/scan`,
/// monté en lecture seule et décrit par un manifeste. Les séries DÉPOSÉES par un médecin
/// vivent sous la racine d'upload, n'ont pas de manifeste, et grandissent pendant le
/// dépôt — les lots arrivent par vingt. Une série fraîchement déposée doit pourtant être
/// analysable et visible immédiatement : c'est tout l'intérêt de l'écran d'import.
/// </summary>
public interface IDatasetCatalog
{
    Task<IReadOnlyList<DatasetSeriesDto>> ListSeriesAsync(CancellationToken ct = default);

    /// <summary>
    /// L'index d'une série, ou <c>null</c> si l'identifiant ne désigne rien de lisible.
    /// </summary>
    Task<SeriesIndexDto?> GetSeriesIndexAsync(string seriesId, CancellationToken ct = default);

    /// <summary>
    /// Le chemin ABSOLU d'une coupe, ou <c>null</c> si la demande sort des racines connues.
    ///
    /// Le confinement se fait ici, dans l'adaptateur qui connaît les racines, et jamais
    /// dans la route : un chemin composé par un client est une entrée hostile, et le corpus
    /// n'est pas anonymisé.
    /// </summary>
    string? ResolveSlicePath(string relativePath);
}
