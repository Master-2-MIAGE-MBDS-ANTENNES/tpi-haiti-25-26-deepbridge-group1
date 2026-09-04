using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Domain.Enums;
using FluentValidation;
using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.AspNetCore.Mvc;

namespace DeepBridge.Api.Endpoints;

public static class AnalysisEndpoints
{
    public static void MapAnalysisEndpoints(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/analysis").RequireAuthorization();

        group.MapGet("/patient/{patientId:guid}", async (
            Guid patientId,
            GetPatientAnalysesUseCase useCase,
            [FromQuery] string? status) =>
        {
            AnalysisStatus? parsedStatus = null;
            if (status is not null)
            {
                if (!Enum.TryParse<AnalysisStatus>(status, ignoreCase: true, out var s))
                    return Results.BadRequest(ApiResponse<IReadOnlyList<AnalysisDto>>.ValidationError(
                        [new ApiError("status", $"Statut invalide : '{status}'. Valeurs acceptées : pending, running, completed, failed.")]));
                parsedStatus = s;
            }

            var analyses = await useCase.ExecuteAsync(patientId, parsedStatus);
            var response = ApiResponse<IReadOnlyList<AnalysisDto>>.OkList(
                analyses,
                $"{analyses.Count} analyse(s) récupérée(s)",
                analyses.Count, 0, analyses.Count);
            return Results.Ok(response);
        })
        .WithName("GetPatientAnalyses")
        .WithTags("Analyses");

        group.MapPost("/", async (
            CreateAnalysisRequest req,
            CreateAnalysisUseCase useCase,
            IAnalysisQueue queue,
            IValidator<CreateAnalysisRequest> validator) =>
        {
            var validation = await validator.ValidateAsync(req);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage));
                return Results.UnprocessableEntity(ApiResponse<AnalysisDto>.ValidationError(errors));
            }

            var (result, error) = await useCase.ExecuteAsync(req);
            if (error is not null)
                return Results.NotFound(ApiResponse<AnalysisDto>.NotFound(error));

            if (!queue.TryEnqueue(Guid.Parse(result!.Id)))
                return Results.StatusCode(503);

            return Results.Created($"/analysis/{result.Id}",
                ApiResponse<AnalysisDto>.Created(result, Messages.Analysis.Launched));
        })
        .WithName("CreateAnalysis")
        .WithTags("Analyses")
        .RequireRateLimiting("analysis");

        group.MapGet("/{id:guid}", async (Guid id, GetAnalysisUseCase useCase) =>
        {
            var analysis = await useCase.ExecuteAsync(id);
            if (analysis is null)
                return Results.NotFound(ApiResponse<AnalysisDto>.NotFound(Messages.Analysis.NotFound));

            return Results.Ok(ApiResponse<AnalysisDto>.Ok(analysis, Messages.Analysis.Retrieved));
        })
        .WithName("GetAnalysis")
        .WithTags("Analyses");

        group.MapDelete("/{id:guid}", async (Guid id, DeleteAnalysisUseCase useCase) =>
        {
            var found = await useCase.ExecuteAsync(id);
            if (!found)
                return Results.NotFound(ApiResponse<object>.NotFound(Messages.Analysis.NotFound));

            return Results.Ok(ApiResponse<object?>.Ok(null, Messages.Analysis.Deleted));
        })
        .WithName("DeleteAnalysis")
        .WithTags("Analyses");

        group.MapPost("/{id:guid}/retry", async (Guid id, RetryAnalysisUseCase useCase) =>
        {
            var (result, error) = await useCase.ExecuteAsync(id);

            if (result is null && error == Messages.Analysis.NotFound)
                return Results.NotFound(ApiResponse<AnalysisDto>.NotFound(error));

            if (result is null && error == Messages.Analysis.QueueFull)
                return Results.StatusCode(503);

            if (result is null)
                return Results.Conflict(ApiResponse<AnalysisDto>.Conflict(error!));

            return Results.Ok(ApiResponse<AnalysisDto>.Ok(result, Messages.Analysis.Retried));
        })
        .WithName("RetryAnalysis")
        .WithTags("Analyses")
        .RequireRateLimiting("analysis");
    }
}
