using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

/// <summary>
/// Énumère les séries du corpus proposables à l'analyse. Ne lit aucun pixel : la
/// visionneuse va chercher les coupes ailleurs.
/// </summary>
public interface IDatasetCatalog
{
    Task<IReadOnlyList<DatasetSeriesDto>> ListSeriesAsync(CancellationToken ct = default);
}
