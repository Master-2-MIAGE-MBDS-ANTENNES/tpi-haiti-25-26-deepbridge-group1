using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Dashboard;

public class GetDashboardSummaryUseCase(IDashboardRepository repo)
{
    public async Task<DashboardSummaryDto> ExecuteAsync(CancellationToken ct = default)
    {
        var counts = await repo.GetCountsAsync(ct);
        var avgTime = await repo.GetAvgCompletionTimeSecondsAsync(ct);

        var total = counts.Pending + counts.Running + counts.Completed + counts.Failed;
        var finished = counts.Completed + counts.Failed;
        var successRate = finished == 0 ? 0.0 : Math.Round((double)counts.Completed / finished * 100, 1);

        return new DashboardSummaryDto(
            TotalPatients: counts.TotalPatients,
            TotalAnalyses: total,
            AnalysesByStatus: new DashboardStatusCountsDto(
                counts.Pending, counts.Running, counts.Completed, counts.Failed),
            SuccessRate: successRate,
            AvgCompletionTimeSeconds: avgTime.HasValue ? Math.Round(avgTime.Value, 1) : null);
    }
}
