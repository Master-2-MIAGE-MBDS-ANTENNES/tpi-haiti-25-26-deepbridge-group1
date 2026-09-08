using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Dashboard;

public class GetRecentAnalysesUseCase(IDashboardRepository repo)
{
    public async Task<IReadOnlyList<DashboardRecentAnalysisDto>> ExecuteAsync(
        int limit = 10, CancellationToken ct = default)
    {
        var rows = await repo.GetRecentAsync(Math.Clamp(limit, 1, 50), ct);

        return rows.Select(r => new DashboardRecentAnalysisDto(
            Id: r.Id.ToString(),
            PatientName: $"{r.PatientFirstName} {r.PatientLastName}",
            Status: r.Status,
            NascetRight: r.NascetRight,
            NascetLeft: r.NascetLeft,
            Recommendation: r.Recommendation,
            CompletedAt: r.CompletedAt?.ToString("O")))
            .ToList();
    }
}
