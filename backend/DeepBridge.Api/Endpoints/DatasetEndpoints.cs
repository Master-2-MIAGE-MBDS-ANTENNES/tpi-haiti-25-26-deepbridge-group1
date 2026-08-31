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

        // L'identifiant est un SEGMENT unique — il ne contient pas de barre oblique, par
        // construction (voir `ManifestDatasetCatalog`). Un `/` encodé en `%2F` serait décodé
        // par le routage avant comparaison, et la route ne correspondrait plus.
        app.MapGet("/dataset/series/{seriesId}/files", async (
            string seriesId, IDatasetCatalog catalog, CancellationToken ct) =>
        {
            var index = await catalog.GetSeriesIndexAsync(seriesId, ct);
            return index is null
                ? Results.NotFound(ApiResponse<object>.NotFound($"Série inconnue : {seriesId}"))
                : Results.Ok(ApiResponse<SeriesIndexDto>.Ok(
                    index, $"{index.Slices.Count} coupe(s), triées par {index.SortedBy}"));
        })
        .RequireAuthorization()
        .WithName("GetSeriesIndex")
        .WithTags("Dataset");

        // Une coupe, telle quelle.
        //
        // AUTHENTIFIÉE comme le reste : le corpus n'est PAS anonymisé — les captures
        // portent nom, date de naissance et établissement gravés dans les pixels. Une
        // route d'images ouverte les distribuerait à qui connaît un chemin.
        //
        // Le confinement de chemin est fait par l'adaptateur, qui connaît les racines ;
        // cette route ne compose aucun chemin elle-même.
        app.MapGet("/dataset/files/{**path}", (
            string path, IDatasetCatalog catalog) =>
        {
            var file = catalog.ResolveSlicePath(path);
            return file is null
                ? Results.NotFound(ApiResponse<object>.NotFound("Coupe refusée ou absente"))
                : Results.File(file, "application/dicom", Path.GetFileName(file));
        })
        .RequireAuthorization()
        .WithName("GetDatasetFile")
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

        app.MapPost("/segment/prompt", async (
            SegmentPromptRequestDto req,
            ISegmentationPrompter prompter,
            CancellationToken ct) =>
        {
            try
            {
                var mask = await prompter.PromptAsync(req, ct);
                return Results.Ok(ApiResponse<SegmentPromptResponseDto>.Ok(
                    mask, $"Masque RLE — {mask.Rows}×{mask.Columns}, segment {mask.SegmentIndex}"));
            }
            catch (InvalidOperationException ex)
            {
                // 501 ou worker injoignable : le motif vient du worker, déjà lisible.
                return Results.Problem(ex.Message, statusCode: 503);
            }
        })
        .RequireAuthorization()
        .WithName("PostSegmentPrompt")
        .WithTags("Dataset");
    }
}
