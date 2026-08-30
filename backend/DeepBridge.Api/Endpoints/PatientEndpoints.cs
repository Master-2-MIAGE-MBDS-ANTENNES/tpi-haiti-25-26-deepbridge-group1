using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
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
            // Sans ces valeurs par défaut, `skip` et `limit` étant non nullables, une
            // requête qui les omet est rejetée en 400 AVANT d'entrer ici — et le garde-fou
            // ci-dessous n'était donc jamais atteint. Il reste utile pour un `limit` négatif.
            if (limit <= 0) limit = 20;
            var patients = await useCase.ExecuteAsync(search, skip, limit);
            var response = ApiResponse<IReadOnlyList<PatientDto>>.OkList(
                patients,
                $"{patients.Count} patient(s) récupéré(s)",
                patients.Count, skip, limit);
            return Results.Ok(response);
        })
        .WithName("GetPatients")
        .WithTags("Patients");

        group.MapGet("/{id:guid}", async (Guid id, GetPatientUseCase useCase) =>
        {
            var patient = await useCase.ExecuteAsync(id);
            if (patient is null)
                return Results.NotFound(ApiResponse<PatientDto>.NotFound("Patient non trouvé"));

            return Results.Ok(ApiResponse<PatientDto>.Ok(patient, "Patient récupéré avec succès"));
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
                ApiResponse<PatientDto>.Created(result, "Patient créé avec succès"));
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
                return Results.NotFound(ApiResponse<PatientDto>.NotFound("Patient non trouvé"));

            return Results.Ok(ApiResponse<PatientDto>.Ok(result, "Patient mis à jour avec succès"));
        })
        .WithName("UpdatePatient")
        .WithTags("Patients");

        group.MapDelete("/{id:guid}", async (Guid id, DeletePatientUseCase useCase) =>
        {
            var found = await useCase.ExecuteAsync(id);
            if (!found)
                return Results.NotFound(ApiResponse<object>.NotFound("Patient non trouvé"));

            return Results.Ok(ApiResponse<object>.Ok(null, "Patient supprimé avec succès"));
        })
        .WithName("DeletePatient")
        .WithTags("Patients");

        group.MapPost("/{id:guid}/dicom/upload", async (
            Guid id,
            IFormFile file,
            IFileStorageService storage,
            GetPatientUseCase getPatient) =>
        {
            if (file is null || file.Length == 0)
                return Results.BadRequest(ApiResponse<object>.ValidationError(
                    [new ApiError("file", "Aucun fichier fourni")]));

            var ext = Path.GetExtension(file.FileName).ToLowerInvariant();
            if (ext is not (".dcm" or ".zip" or ".tar" or ".gz"))
                return Results.UnprocessableEntity(ApiResponse<object>.ValidationError(
                    [new ApiError("file", "Format non accepté. Formats valides : .dcm, .zip, .tar, .gz")]));

            var patient = await getPatient.ExecuteAsync(id);
            if (patient is null)
                return Results.NotFound(ApiResponse<object>.NotFound("Patient non trouvé"));

            await using var stream = file.OpenReadStream();
            var path = await storage.SaveDicomAsync(id, stream, file.FileName);
            return Results.Ok(ApiResponse<DicomUploadResponse>.Ok(
                new DicomUploadResponse(path, file.FileName, file.Length),
                "Fichier DICOM uploadé avec succès"));
        })
        .WithName("UploadDicom")
        .WithTags("Patients")
        .DisableAntiforgery();
    }
}
