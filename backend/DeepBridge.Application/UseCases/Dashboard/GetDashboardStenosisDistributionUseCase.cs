using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Dashboard;

public class GetDashboardStenosisDistributionUseCase(IDashboardRepository repo)
{
    public async Task<DashboardStenosisDistributionDto> ExecuteAsync(CancellationToken ct = default)
    {
        var analyses = await repo.GetCompletedWithStenosisAsync(ct);

        var rightValues = analyses
            .Where(a => a.RightCarotid is not null)
            .Select(a => a.RightCarotid!)
            .ToList();

        var leftValues = analyses
            .Where(a => a.LeftCarotid is not null)
            .Select(a => a.LeftCarotid!)
            .ToList();

        return new DashboardStenosisDistributionDto(
            Right: new DashboardStenosisSideDto(
                Mild:     rightValues.Count(r => r.Severity == "mild"),
                Moderate: rightValues.Count(r => r.Severity == "moderate"),
                Severe:   rightValues.Count(r => r.Severity == "severe")),
            Left: new DashboardStenosisSideDto(
                Mild:     leftValues.Count(l => l.Severity == "mild"),
                Moderate: leftValues.Count(l => l.Severity == "moderate"),
                Severe:   leftValues.Count(l => l.Severity == "severe")),
            AvgNascetRight: rightValues.Count > 0
                ? Math.Round(rightValues.Average(r => r.NascetPercent), 1)
                : null,
            AvgNascetLeft: leftValues.Count > 0
                ? Math.Round(leftValues.Average(l => l.NascetPercent), 1)
                : null);
    }
}
