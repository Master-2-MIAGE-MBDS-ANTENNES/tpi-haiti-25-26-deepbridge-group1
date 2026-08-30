using DeepBridge.Domain.Entities;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.AspNetCore.Mvc;
using System.IO.Compression;
using System.Text.RegularExpressions;

namespace DeepBridge.Api.Endpoints;

/// <summary>
/// Les sorties d'une analyse : masques, aperçus, profil, rapport.
///
/// Le worker écrit dans <c>/data/outputs/{analysisId}/</c>, volume monté en LECTURE SEULE
/// dans ce conteneur — les droits d'écriture encodent la propriété : le worker produit,
/// l'API sert.
/// </summary>
public static partial class AnalysisOutputEndpoints
{
    /// <summary>
    /// La liste blanche, et rien d'autre n'est servi.
    ///
    /// Elle est appliquée à la LISTE comme au TÉLÉCHARGEMENT : un fichier absent de la
    /// liste n'est pas listé et ne se télécharge pas. Deux règles séparées auraient fini
    /// par diverger, et c'est par cet écart qu'on sert un fichier qu'on croyait caché.
    /// </summary>
    private static string? KindOf(string fileName) => fileName switch
    {
        "carotid_seg.dcm" => "dicom_seg",
        "mask_right.nii.gz" or "mask_left.nii.gz" => "mask",
        "diameter_profile.json" => "profile",
        "report.md" or "report.html" => "report",
        _ when PreviewName().IsMatch(fileName) => "preview",
        _ => null,
    };

    // `analysis.json` n'est volontairement PAS servi : c'est le payload rendu au backend,
    // pas un artefact destiné au client. Il est déjà restitué par GET /analysis/{id}.
    [GeneratedRegex(@"^preview_[a-z]+\.png$")]
    private static partial Regex PreviewName();

    private static readonly Dictionary<string, string> ContentTypes = new()
    {
        [".dcm"] = "application/dicom",
        [".gz"] = "application/gzip",
        [".png"] = "image/png",
        [".json"] = "application/json",
        [".md"] = "text/markdown; charset=utf-8",
        [".html"] = "text/html; charset=utf-8",
    };

    public static void MapAnalysisOutputEndpoints(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/analysis").RequireAuthorization();

        group.MapGet("/{id:guid}/outputs", async (
            Guid id,
            IAnalysisQueryRepository analyses,
            IConfiguration config,
            CancellationToken ct) =>
        {
            if (await analyses.GetByIdAsync(id, ct) is not { } analysis)
                return Results.NotFound(ApiResponse<object>.NotFound("Analyse non trouvée"));

            var directory = OutputDirectory(config, analysis);
            if (!Directory.Exists(directory))
                return Results.Ok(ApiResponse<IReadOnlyList<ArtifactDto>>.OkList(
                    [], "Aucune sortie pour cette analyse", 0, 0, 0));

            var artifacts = Artifacts(directory, id);
            return Results.Ok(ApiResponse<IReadOnlyList<ArtifactDto>>.OkList(
                artifacts, $"{artifacts.Count} sortie(s)", artifacts.Count, 0, artifacts.Count));
        })
        .WithName("GetAnalysisOutputs")
        .WithTags("Analyses");

        group.MapGet("/{id:guid}/outputs/{fileName}", async (
            Guid id,
            string fileName,
            IAnalysisQueryRepository analyses,
            IConfiguration config,
            HttpContext http,
            CancellationToken ct) =>
        {
            if (await analyses.GetByIdAsync(id, ct) is not { } analysis)
                return Results.NotFound(ApiResponse<object>.NotFound("Analyse non trouvée"));

            var directory = OutputDirectory(config, analysis);

            // Le nom demandé doit correspondre à une entrée RÉELLEMENT listée : la
            // traversée de répertoire est donc structurellement impossible, il n'y a pas de
            // concaténation d'un chemin fourni par l'appelant.
            var artifact = Directory.Exists(directory)
                ? Artifacts(directory, id).FirstOrDefault(a => a.Name == fileName)
                : null;

            if (artifact is null)
                return Results.NotFound(ApiResponse<object>.NotFound(
                    $"Sortie '{fileName}' introuvable pour cette analyse"));

            var path = Path.Combine(directory, artifact.Name);
            var extension = Path.GetExtension(path).ToLowerInvariant();
            var contentType = ContentTypes.GetValueOrDefault(extension, "application/octet-stream");
            var bytes = await File.ReadAllBytesAsync(path, ct);

            // Le DICOM SEG pèse ~34 Mo bruts et ~0,08 Mo gzippé : facteur 300, pas une
            // optimisation de confort. Ni les PNG ni les .nii.gz ne sont recompressés — ils
            // le sont déjà, et un second passage les alourdirait.
            var alreadyCompressed = extension is ".gz" or ".png";
            var acceptsGzip = http.Request.Headers.AcceptEncoding.ToString().Contains("gzip");
            if (acceptsGzip && !alreadyCompressed)
            {
                using var buffer = new MemoryStream();
                using (var gzip = new GZipStream(buffer, CompressionLevel.Optimal, leaveOpen: true))
                    await gzip.WriteAsync(bytes, ct);
                http.Response.Headers.ContentEncoding = "gzip";
                bytes = buffer.ToArray();
            }

            return Results.File(bytes, contentType, artifact.Name);
        })
        .WithName("GetAnalysisOutputFile")
        .WithTags("Analyses");
    }

    /// <summary>
    /// Le chemin est DÉRIVÉ, jamais interprété (docs/decisions.md §12). L'identité d'une
    /// analyse est son <c>Id</c> ; le patient vient de la base, et l'URL publique ne le
    /// mentionne pas. Un dossier déplacé n'a donc aucun effet sur cette route.
    ///
    /// La hiérarchie existe pour l'humain : elle rend `ls` et `rm -rf` utiles sur un
    /// patient — ce dernier point n'est pas un confort sur des données de santé.
    /// </summary>
    private static string OutputDirectory(IConfiguration config, Analysis analysis) =>
        Path.Combine(config["Storage:OutputsBasePath"] ?? "/data/outputs",
                     analysis.PatientId.ToString(), "analyses", analysis.Id.ToString());

    private static List<ArtifactDto> Artifacts(string directory, Guid id) =>
        [.. new DirectoryInfo(directory).EnumerateFiles()
            .Select(f => (File: f, Kind: KindOf(f.Name)))
            .Where(x => x.Kind is not null)
            .OrderBy(x => x.File.Name, StringComparer.Ordinal)
            .Select(x => new ArtifactDto(
                x.File.Name, x.Kind!, x.File.Length,
                $"/analysis/{id}/outputs/{x.File.Name}"))];
}

public record ArtifactDto(string Name, string Kind, long Bytes, string Url);
