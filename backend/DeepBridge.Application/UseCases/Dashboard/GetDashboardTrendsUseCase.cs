using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Dashboard;

public class GetDashboardTrendsUseCase(IDashboardRepository repo)
{
    public async Task<DashboardTrendsDto> ExecuteAsync(string period, CancellationToken ct = default)
    {
        var (days, label) = period switch
        {
            "7d"  => (7,  "7d"),
            "90d" => (90, "90d"),
            _     => (30, "30d"),
        };

        var to = DateTime.UtcNow;
        var from = to.AddDays(-days);

        var rows = await repo.GetDailyTrendsAsync(from, to, ct);

        // Fill every day in the range, even days with 0 analyses
        var points = new List<DashboardTrendPointDto>(days);
        for (var d = 0; d < days; d++)
        {
            var date = DateOnly.FromDateTime(from.AddDays(d));
            var row = rows.FirstOrDefault(r => r.Date == date);
            points.Add(new DashboardTrendPointDto(
                Date: date.ToString("yyyy-MM-dd"),
                Total: row.Total,
                Completed: row.Completed,
                Failed: row.Failed));
        }

        return new DashboardTrendsDto(label, points);
    }
}
