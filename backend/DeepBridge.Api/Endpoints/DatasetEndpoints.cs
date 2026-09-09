using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using FluentValidation;
using Microsoft.AspNetCore.Mvc;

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
        app.MapGet("/dataset/series", async (
            IDatasetCatalog catalog,
            [FromQuery] string? search,
            [FromQuery] int skip  = 0,
            [FromQuery] int limit = 20,
            CancellationToken ct  = default) =>
        {
            const int MaxLimit = 200;
            if (skip  < 0) skip  = 0;
            if (limit <= 0) limit = 20;
            if (limit > MaxLimit) limit = MaxLimit;

            var all = await catalog.ListSeriesAsync(ct);

            // Filtre optionnel : label ou description, insensible à la casse
            var filtered = string.IsNullOrWhiteSpace(search)
                ? all
                : (IReadOnlyList<DatasetSeriesDto>)all
                    .Where(s => s.Label.Contains(search, StringComparison.OrdinalIgnoreCase)
                             || (s.Description?.Contains(search, StringComparison.OrdinalIgnoreCase) ?? false))
                    .ToList();

            var page = filtered.Skip(skip).Take(limit).ToList();
            return Results.Ok(ApiResponse<IReadOnlyList<DatasetSeriesDto>>.OkList(
                page, $"{page.Count} série(s) sur {filtered.Count}", filtered.Count, skip, limit));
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
        .RequireRateLimiting("dicom-slices")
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
            IAnalysisQueryRepository analyses,
            ISegmentationPrompter prompter,
            IValidator<SegmentPromptRequestDto> validator,
            CancellationToken ct) =>
        {
            var validation = await validator.ValidateAsync(req, ct);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage)).ToList();
                return Results.UnprocessableEntity(ApiResponse<SegmentPromptResponseDto>.ValidationError(errors));
            }

            // Le chemin de la série est DÉDUIT de l'analyse, jamais reçu du navigateur.
            // Sans cela, un utilisateur authentifié pourrait désigner n'importe quelle
            // série montée sous /data.
            var analysis = await analyses.GetByIdAsync(req.AnalysisId, ct);
            if (analysis is null)
            {
                return Results.NotFound(ApiResponse<object>.NotFound(
                    $"Analyse {req.AnalysisId} introuvable."));
            }

            var worker = new SegmentPromptWorkerRequestDto
            {
                SeriesPath = analysis.DicomPath,
                SopInstanceUid = req.SopInstanceUid,
                SegmentIndex = req.SegmentIndex,
                Points = req.Points,
                Box = req.Box,
            };

            try
            {
                var mask = await prompter.PromptAsync(worker, ct);
                return Results.Ok(ApiResponse<SegmentPromptResponseDto>.Ok(
                    mask, $"Masque RLE — {mask.Rows}×{mask.Columns}, segment {mask.SegmentIndex}"));
            }
            catch (SegmentationBusyException ex)
            {
                // 409 : une analyse tourne, la mémoire est prise. Le service marche —
                // annoncer 503 ferait croire à une fonction absente.
                return Results.Problem(ex.Message, statusCode: 409);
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

        app.MapPost("/segment/propagate", async (
            SegmentPropagateRequestDto req,
            IAnalysisQueryRepository analyses,
            ISegmentationPrompter prompter,
            IValidator<SegmentPropagateRequestDto> validator,
            CancellationToken ct) =>
        {
            var validation = await validator.ValidateAsync(req, ct);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage)).ToList();
                return Results.UnprocessableEntity(ApiResponse<SegmentPropagateResponseDto>.ValidationError(errors));
            }

            // Même règle que /segment/prompt : le chemin vient de l'analyse, pas du
            // navigateur. C'est le second appelant, et c'est pour lui que la décision a
            // été prise avant qu'il n'existe.
            var analysis = await analyses.GetByIdAsync(req.AnalysisId, ct);
            if (analysis is null)
            {
                return Results.NotFound(ApiResponse<object>.NotFound(
                    $"Analyse {req.AnalysisId} introuvable."));
            }

            var worker = new SegmentPropagateWorkerRequestDto
            {
                SeriesPath = analysis.DicomPath,
                SopInstanceUid = req.SopInstanceUid,
                SegmentIndex = req.SegmentIndex,
                Points = req.Points,
                Box = req.Box,
                Direction = req.Direction,
                SliceCount = req.SliceCount,
            };

            try
            {
                var masks = await prompter.PropagateAsync(worker, ct);
                return Results.Ok(ApiResponse<SegmentPropagateResponseDto>.Ok(
                    masks, $"{masks.Slices.Count} coupes segmentées, segment {masks.SegmentIndex}"));
            }
            catch (SegmentationBusyException ex)
            {
                // 409 : la mémoire du worker est prise. Le service marche — annoncer 503
                // ferait croire à une fonction absente.
                return Results.Problem(ex.Message, statusCode: 409);
            }
            catch (InvalidOperationException ex)
            {
                // 501 ou worker injoignable : le motif vient du worker, déjà lisible.
                return Results.Problem(ex.Message, statusCode: 503);
            }
        })
        .RequireAuthorization()
        .WithName("PostSegmentPropagate")
        .WithTags("Dataset");
    }
}
