using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Dashboard;
using Microsoft.AspNetCore.Mvc;

namespace DeepBridge.Api.Endpoints;

public static class DashboardEndpoints
{
    public static void MapDashboardEndpoints(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/dashboard").RequireAuthorization().WithTags("Dashboard");

        group.MapGet("/summary", async (
            GetDashboardSummaryUseCase useCase,
            CancellationToken ct) =>
        {
            var result = await useCase.ExecuteAsync(ct);
            return Results.Ok(ApiResponse<DashboardSummaryDto>.Ok(result, "Résumé du dashboard"));
        })
        .WithName("GetDashboardSummary");

        group.MapGet("/trends", async (
            [FromQuery] string? period,
            GetDashboardTrendsUseCase useCase,
            CancellationToken ct) =>
        {
            var result = await useCase.ExecuteAsync(period ?? "30d", ct);
            return Results.Ok(ApiResponse<DashboardTrendsDto>.Ok(result, "Tendances récupérées"));
        })
        .WithName("GetDashboardTrends");

        group.MapGet("/stenosis-distribution", async (
            GetDashboardStenosisDistributionUseCase useCase,
            CancellationToken ct) =>
        {
            var result = await useCase.ExecuteAsync(ct);
            return Results.Ok(ApiResponse<DashboardStenosisDistributionDto>.Ok(result, "Distribution récupérée"));
        })
        .WithName("GetDashboardStenosisDistribution");

        group.MapGet("/queue", async (
            IAnalysisQueryRepository analysisRepo,
            ISegmentationStatusProvider mlStatus,
            CancellationToken ct) =>
        {
            var incomplete = await analysisRepo.GetIncompleteAsync(ct);
            var pending = incomplete.Count(a => a.Status == Domain.Enums.AnalysisStatus.Pending);
            var running = incomplete.Count(a => a.Status == Domain.Enums.AnalysisStatus.Running);

            bool mlReady;
            try { mlReady = (await mlStatus.GetStatusAsync(ct)).Available; }
            catch { mlReady = false; }

            var result = new DashboardQueueDto(pending, running, mlReady);
            return Results.Ok(ApiResponse<DashboardQueueDto>.Ok(result, "Statut de la queue"));
        })
        .WithName("GetDashboardQueue");

        group.MapGet("/recent", async (
            [FromQuery] int? limit,
            GetRecentAnalysesUseCase useCase,
            CancellationToken ct) =>
        {
            var result = await useCase.ExecuteAsync(limit ?? 10, ct);
            return Results.Ok(ApiResponse<IReadOnlyList<DashboardRecentAnalysisDto>>.OkList(
                result, "Analyses récentes récupérées", result.Count, 0, result.Count));
        })
        .WithName("GetDashboardRecent");
    }
}
