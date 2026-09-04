using System.IO.Compression;
using System.Text.Json;
using System.Text.RegularExpressions;
using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Entities;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Options;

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
        // Une révision corrigée par le médecin, et sa provenance. Sans ces deux lignes,
        // le fichier existerait sur le disque mais serait INVISIBLE dans la liste, la
        // même règle blanche servant à lister et à télécharger. Une correction qu'on ne
        // peut pas relire ne vaut rien.
        _ when RevisionName().IsMatch(fileName) => "revision",
        _ when RevisionProvenanceName().IsMatch(fileName) => "revision_provenance",
        _ => null,
    };

    // `analysis.json` n'est volontairement PAS servi : c'est le payload rendu au backend,
    // pas un artefact destiné au client. Il est déjà restitué par GET /analysis/{id}.
    [GeneratedRegex(@"^preview_[a-z]+\.png$")]
    private static partial Regex PreviewName();

    [GeneratedRegex(@"^carotid_seg\.rev[1-9][0-9]*\.dcm$")]
    private static partial Regex RevisionName();

    [GeneratedRegex(@"^carotid_seg\.rev[1-9][0-9]*\.json$")]
    private static partial Regex RevisionProvenanceName();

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
            IOptions<StorageOptions> storageOptions,
            CancellationToken ct) =>
        {
            if (await analyses.GetByIdAsync(id, ct) is not { } analysis)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Analysis.NotFound));

            var directory = OutputDirectory(storageOptions.Value, analysis);
            if (!Directory.Exists(directory))
                return Results.NotFound(ApiResponse<object>.NotFound(
                    "Aucune sortie produite pour cette analyse (worker pas encore passé ou dossier supprimé)"));

            var artifacts = Artifacts(directory, id);
            var message = artifacts.Count == 0
                ? "Dossier présent mais aucun fichier reconnu (analyse peut-être encore en cours)"
                : $"{artifacts.Count} sortie(s)";
            return Results.Ok(ApiResponse<IReadOnlyList<ArtifactDto>>.OkList(
                artifacts, message, artifacts.Count, 0, artifacts.Count));
        })
        .WithName("GetAnalysisOutputs")
        .WithTags("Analyses");

        group.MapGet("/{id:guid}/outputs/{fileName}", async (
            Guid id,
            string fileName,
            IAnalysisQueryRepository analyses,
            IOptions<StorageOptions> storageOptions,
            HttpContext http,
            CancellationToken ct) =>
        {
            if (await analyses.GetByIdAsync(id, ct) is not { } analysis)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Analysis.NotFound));

            var directory = OutputDirectory(storageOptions.Value, analysis);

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

        group.MapGet("/{id:guid}/revisions", async (Guid id, ListMaskRevisionsUseCase useCase, CancellationToken ct) =>
        {
            var (result, error) = await useCase.ExecuteAsync(id, ct);
            if (result is null)
                return Results.NotFound(ApiResponse<object>.NotFound(error!));

            return Results.Ok(ApiResponse<IReadOnlyList<MaskRevisionDto>>.OkList(
                result, $"{result.Count} révision(s)", result.Count, 0, result.Count));
        })
        .WithName("GetAnalysisRevisions")
        .WithTags("Analyses");

        // Le seul POST de ce fichier, et il n'écrit rien lui-même : `/data/outputs` est
        // monté en LECTURE SEULE ici. Une révision est un masque, et les masques sont
        // écrits par le worker — c'est la règle de propriété inscrite dans le compose.
        // Le worker possède aussi la chaîne de mesure : remesurer là-bas garantit que la
        // révision et l'analyse partagent le même recadrage, donc qu'elles se comparent.
        group.MapPost("/{id:guid}/outputs/revision", async (
            Guid id,
            IFormFile seg,
            IAnalysisQueryRepository analyses,
            IMaskRevisionRelay relay,
            IMaskRevisionCommandRepository revisionRepo,
            IFileStorageService storage,
            ILoggerFactory loggers,
            HttpContext http,
            CancellationToken ct) =>
        {
            var analysis = await analyses.GetByIdAsync(id, ct);
            if (analysis is null)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Analysis.NotFound));

            if (seg.Length == 0)
                return Results.BadRequest(ApiResponse<object>.ValidationError(
                    [new ApiError("seg", "Aucun masque fourni")]));

            if (!Path.GetExtension(seg.FileName).Equals(".dcm", StringComparison.OrdinalIgnoreCase))
                return Results.UnprocessableEntity(ApiResponse<object>.ValidationError(
                    [new ApiError("seg", "Une révision est un DICOM SEG (.dcm)")]));

            // L'auteur vient du JETON, jamais du corps : une provenance que l'appelant
            // peut écrire lui-même ne prouve rien, et c'est une trace de correction sur
            // des données de santé.
            var author = http.User.FindFirst("preferred_username")?.Value
                         ?? http.User.Identity?.Name
                         ?? "inconnu";

            // Le DICOM est bufferisé en mémoire avant d'être envoyé au worker :
            // cela permet de relire le buffer pour le backup sans retoucher le stream
            // de l'IFormFile, qui n'est pas seekable.
            using var buffer = new MemoryStream((int)seg.Length);
            await seg.CopyToAsync(buffer, ct);
            buffer.Position = 0;

            var revision = await relay.SubmitAsync(id, analysis.PatientId, analysis.DicomPath,
                                                   analysis.ModelVariant.ToString().ToLowerInvariant(),
                                                   author, buffer, seg.FileName, ct);

            var entity = MaskRevision.Create(
                id, revision.Revision, revision.File, author,
                JsonSerializer.Serialize(revision.Measurements));
            await revisionRepo.AddAsync(entity, ct);

            // Backup indépendant du volume outputs — en cas de corruption du volume,
            // les révisions médicales restent récupérables.
            try
            {
                buffer.Position = 0;
                await storage.BackupRevisionAsync(
                    analysis.PatientId, id, revision.Revision, buffer, seg.FileName, ct);
            }
            catch (Exception ex)
            {
                loggers.CreateLogger("AnalysisOutputEndpoints")
                       .LogWarning(ex, "Backup révision {Rev} analyse {Id} échoué — révision DB+worker conservée.",
                                   revision.Revision, id);
            }

            return Results.Ok(ApiResponse<MaskRevisionDto>.Ok(
                revision, $"Révision {revision.Revision} enregistrée"));
        })
        // Le DICOM SEG d'une série cervicale pèse ~27 Mo, et l'enveloppe multipart s'y
        // ajoute : la limite par défaut de Kestrel (~28,6 Mio) se franchit sans prévenir,
        // et le 413 qui en résulte ressemble à une erreur CORS côté navigateur.
        .WithMetadata(new RequestSizeLimitAttribute(128 * 1024 * 1024))
        .WithName("PostAnalysisMaskRevision")
        .WithTags("Analyses")
        // Comme la route d'upload : une route minimale qui reçoit un `IFormFile` exige
        // sinon `app.UseAntiforgery()`, absent de cette application. La protection CSRF
        // n'aurait rien à protéger ici — l'authentification passe par un jeton porteur,
        // pas par un cookie, donc aucun navigateur n'envoie d'identifiant tout seul.
        .DisableAntiforgery();
    }

    /// <summary>
    /// Le chemin est DÉRIVÉ, jamais interprété (docs/decisions.md §12). L'identité d'une
    /// analyse est son <c>Id</c> ; le patient vient de la base, et l'URL publique ne le
    /// mentionne pas. Un dossier déplacé n'a donc aucun effet sur cette route.
    ///
    /// La hiérarchie existe pour l'humain : elle rend `ls` et `rm -rf` utiles sur un
    /// patient — ce dernier point n'est pas un confort sur des données de santé.
    /// </summary>
    private static string OutputDirectory(StorageOptions storage, Analysis analysis) =>
        Path.Combine(storage.OutputsBasePath, analysis.PatientId.ToString(), "analyses", analysis.Id.ToString());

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
