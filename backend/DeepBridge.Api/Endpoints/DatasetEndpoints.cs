using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Api.Endpoints;

/// <summary>
/// Les deux routes que le frontend interroge au chargement et qui n'existaient pas encore
/// côté .NET : elles étaient servies par <c>ml/tools/fixture_server.py</c>. Le contrat est
/// donc repris tel quel, pas réinventé (cf. <c>docs/flux-analyse.md</c>).
/// </summary>
public static class DatasetEndpoints
{
    public static void MapDatasetEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapGet("/dataset/series", async (IDatasetCatalog catalog, CancellationToken ct) =>
        {
            var series = await catalog.ListSeriesAsync(ct);
            return Results.Ok(ApiResponse<IReadOnlyList<DatasetSeriesDto>>.Ok(
                series, $"{series.Count} série(s) proposée(s)"));
        })
        .RequireAuthorization()
        .WithName("GetDatasetSeries")
        .WithTags("Dataset");

        app.MapGet("/segment/status", async (ISegmentationStatusProvider provider,
                                             CancellationToken ct) =>
        {
            // Toujours 200, même worker éteint : `available: false` accompagné de son motif
            // est une réponse, pas une panne. Une 502 ferait afficher « Erreur API » à la
            // place du motif, qui est justement ce que le médecin doit lire.
            var status = await provider.GetStatusAsync(ct);
            return Results.Ok(ApiResponse<SegmentationStatusDto>.Ok(
                status, status.Available ? "Segmentation interactive disponible" : status.Reason));
        })
        .RequireAuthorization()
        .WithName("GetSegmentationStatus")
        .WithTags("Dataset");
    }
}
