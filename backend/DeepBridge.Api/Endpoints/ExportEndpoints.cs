using DeepBridge.Application.DTOs;
using DeepBridge.Application.UseCases.Analyses;

namespace DeepBridge.Api.Endpoints;

public static class ExportEndpoints
{
    public static void MapExportEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapPost("/export/analyses", async (
            ExportAnalysesRequest req,
            ExportAnalysesUseCase useCase,
            CancellationToken ct) =>
        {
            var (data, contentType, fileName, error) = await useCase.ExecuteAsync(req, ct);
            if (error is not null)
                return Results.BadRequest(new { error });
            return Results.File(data, contentType, fileName);
        })
        .RequireAuthorization("AdminOnly")
        .WithName("ExportAnalyses")
        .WithTags("Export");
    }
}
