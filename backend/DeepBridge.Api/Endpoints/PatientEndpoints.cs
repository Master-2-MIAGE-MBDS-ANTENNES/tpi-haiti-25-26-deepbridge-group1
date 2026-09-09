using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Application.UseCases.Patients;
using FluentValidation;
using Microsoft.AspNetCore.Mvc;

namespace DeepBridge.Api.Endpoints;

public static class PatientEndpoints
{
    public static void MapPatientEndpoints(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/patients").RequireAuthorization();

        group.MapGet("/", async (
            GetPatientsUseCase useCase,
            [FromQuery] string? search,
            [FromQuery] int skip = 0,
            [FromQuery] int limit = 20) =>
        {
            const int MaxLimit = 200;
            // Sans ces valeurs par défaut, `skip` et `limit` étant non nullables, une
            // requête qui les omet est rejetée en 400 AVANT d'entrer ici — et le garde-fou
            // ci-dessous n'était donc jamais atteint. Il reste utile pour un `limit` négatif.
            if (skip  < 0) skip  = 0;
            if (limit <= 0) limit = 20;
            if (limit > MaxLimit) limit = MaxLimit;
            var (patients, total) = await useCase.ExecuteAsync(search, skip, limit);
            var response = ApiResponse<IReadOnlyList<PatientDto>>.OkList(
                patients,
                $"{patients.Count} patient(s) récupéré(s) sur {total}",
                total, skip, limit);
            return Results.Ok(response);
        })
        .WithName("GetPatients")
        .WithTags("Patients");

        group.MapGet("/{id:guid}", async (Guid id, GetPatientUseCase useCase) =>
        {
            var patient = await useCase.ExecuteAsync(id);
            if (patient is null)
                return Results.NotFound(ApiResponse<PatientDto>.NotFound(Messages.Patient.NotFound));

            return Results.Ok(ApiResponse<PatientDto>.Ok(patient, Messages.Patient.Retrieved));
        })
        .WithName("GetPatient")
        .WithTags("Patients");

        group.MapPost("/", async (
            CreatePatientRequest req,
            CreatePatientUseCase useCase,
            IValidator<CreatePatientRequest> validator) =>
        {
            var validation = await validator.ValidateAsync(req);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage));
                return Results.UnprocessableEntity(ApiResponse<PatientDto>.ValidationError(errors));
            }

            var (result, error) = await useCase.ExecuteAsync(req);
            if (error is not null)
                return Results.Conflict(ApiResponse<PatientDto>.Conflict(error));

            return Results.Created($"/patients/{result!.Id}",
                ApiResponse<PatientDto>.Created(result, Messages.Patient.Created));
        })
        .WithName("CreatePatient")
        .WithTags("Patients");

        group.MapPut("/{id:guid}", async (
            Guid id,
            UpdatePatientRequest req,
            UpdatePatientUseCase useCase,
            IValidator<UpdatePatientRequest> validator) =>
        {
            var validation = await validator.ValidateAsync(req);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage));
                return Results.UnprocessableEntity(ApiResponse<PatientDto>.ValidationError(errors));
            }

            var (result, _) = await useCase.ExecuteAsync(id, req);
            if (result is null)
                return Results.NotFound(ApiResponse<PatientDto>.NotFound(Messages.Patient.NotFound));

            return Results.Ok(ApiResponse<PatientDto>.Ok(result, Messages.Patient.Updated));
        })
        .WithName("UpdatePatient")
        .WithTags("Patients");

        group.MapDelete("/{id:guid}", async (Guid id, DeletePatientUseCase useCase) =>
        {
            var found = await useCase.ExecuteAsync(id);
            if (!found)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Patient.NotFound));

            return Results.Ok(ApiResponse<object?>.Ok(null, Messages.Patient.Deleted));
        })
        .RequireAuthorization("AdminOnly")
        .WithName("DeletePatient")
        .WithTags("Patients");

        // Un dépôt porte une SÉRIE, donc plusieurs coupes — 558 à 1 355 sur ce corpus. Elles
        // arrivent par lots, et `seriesRef` fait retomber chaque lot dans le même dossier.
        // Le chemin rendu est celui d'un répertoire : c'est ce qu'attend `POST /analysis`.
        group.MapPost("/{id:guid}/dicom/upload", async (
            Guid id,
            IFormFileCollection files,
            IFileStorageService storage,
            GetPatientUseCase getPatient,
            [FromForm] string? seriesRef,
            CancellationToken ct) =>
        {
            if (files.Count == 0)
                return Results.BadRequest(ApiResponse<object>.ValidationError(
                    [new ApiError("files", "Aucun fichier fourni")]));

            var invalide = files.FirstOrDefault(f =>
                Path.GetExtension(f.FileName).ToLowerInvariant() is not (".dcm" or ".zip" or ".tar" or ".gz" or ".cab"));
            if (invalide is not null)
                return Results.UnprocessableEntity(ApiResponse<object>.ValidationError(
                    [new ApiError("files",
                        $"'{invalide.FileName}' : format non accepté. Formats valides : .dcm, .zip, .tar, .gz, .cab")]));

            var patient = await getPatient.ExecuteAsync(id);
            if (patient is null)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Patient.NotFound));

            var streams = files.Select(f => (Content: f.OpenReadStream(), f.FileName)).ToList();
            try
            {
                var dir = await storage.SaveDicomSeriesAsync(id, seriesRef, streams, ct);
                return Results.Ok(ApiResponse<DicomUploadResponse>.Ok(
                    new DicomUploadResponse(dir, Path.GetFileName(dir), files.Count, files.Sum(f => f.Length)),
                    $"{files.Count} coupe(s) déposée(s)"));
            }
            finally
            {
                foreach (var (content, _) in streams) await content.DisposeAsync();
            }
        })
        .WithName("UploadDicom")
        .WithTags("Patients")
        // Une série cervicale, c'est ~1 350 coupes d'environ 0,5 Mo. Le frontend les
        // envoie par lots de 20, mais la limite par défaut de Kestrel (~28,6 Mio) est plus
        // mince que la variabilité des séries, et le 413 qu'elle produit ressemble à une
        // erreur CORS côté navigateur. On la fixe donc explicitement, ici comme partout où
        // un fichier transite.
        .WithMetadata(new RequestSizeLimitAttribute(128 * 1024 * 1024))
        // OBLIGATOIRE sur toute route minimale recevant un `IFormFile` : ASP.NET y attache
        // des métadonnées anti-CSRF, et cette application n'appelle pas `app.UseAntiforgery()`
        // — sans cette ligne, la route rend 500. Le piège s'est déjà refermé deux fois.
        // La protection n'aurait rien à protéger : l'authentification passe par un jeton
        // porteur, pas par un cookie, donc aucun navigateur n'envoie d'identifiant seul.
        .DisableAntiforgery();

        // Route dédiée au viewer : upload + création d'analyse en un seul appel.
        // Le viewer l'appelle quand il n'a pas d'analyse à afficher — plutôt que d'imposer
        // deux allers-retours (POST upload → POST analysis), un seul suffit.
        group.MapPost("/{id:guid}/dicom/upload-and-analyze", async (
            Guid id,
            IFormFileCollection files,
            IFileStorageService storage,
            GetPatientUseCase getPatient,
            CreateAnalysisUseCase createAnalysis,
            IAnalysisQueue queue,
            [FromForm] string? seriesRef,
            [FromForm] string? modelVariant,
            CancellationToken ct) =>
        {
            if (files.Count == 0)
                return Results.BadRequest(ApiResponse<object>.ValidationError(
                    [new ApiError("files", "Aucun fichier fourni")]));

            var invalide = files.FirstOrDefault(f =>
                Path.GetExtension(f.FileName).ToLowerInvariant() is not (".dcm" or ".zip" or ".tar" or ".gz" or ".cab"));
            if (invalide is not null)
                return Results.UnprocessableEntity(ApiResponse<object>.ValidationError(
                    [new ApiError("files",
                        $"'{invalide.FileName}' : format non accepté. Formats valides : .dcm, .zip, .tar, .gz, .cab")]));

            var patient = await getPatient.ExecuteAsync(id);
            if (patient is null)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Patient.NotFound));

            string dir;
            var streams = files.Select(f => (Content: f.OpenReadStream(), f.FileName)).ToList();
            try
            {
                dir = await storage.SaveDicomSeriesAsync(id, seriesRef, streams, ct);
            }
            finally
            {
                foreach (var (content, _) in streams) await content.DisposeAsync();
            }

            var req = new CreateAnalysisRequest(id.ToString(), dir, modelVariant ?? "base");
            var (result, isNew, error) = await createAnalysis.ExecuteAsync(req, ct);
            if (error is not null)
                return Results.UnprocessableEntity(ApiResponse<AnalysisDto>.ValidationError(
                    [new ApiError("analysis", error)]));

            if (isNew && !queue.TryEnqueue(Guid.Parse(result!.Id)))
                return Results.StatusCode(503);

            return Results.Created($"/analysis/{result!.Id}",
                ApiResponse<AnalysisDto>.Created(result, Messages.Analysis.Launched));
        })
        .WithName("UploadAndAnalyze")
        .WithTags("Patients")
        .WithMetadata(new RequestSizeLimitAttribute(128 * 1024 * 1024))
        .DisableAntiforgery()
        .RequireRateLimiting("analysis");
    }
}
