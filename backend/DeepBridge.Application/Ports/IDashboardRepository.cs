using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IDashboardRepository
{
    Task<DashboardCounts> GetCountsAsync(CancellationToken ct = default);
    Task<double?> GetAvgCompletionTimeSecondsAsync(CancellationToken ct = default);
    Task<IReadOnlyList<(DateOnly Date, int Total, int Completed, int Failed)>> GetDailyTrendsAsync(DateTime from, DateTime to, CancellationToken ct = default);
    Task<IReadOnlyList<Analysis>> GetCompletedWithStenosisAsync(CancellationToken ct = default);
    Task<IReadOnlyList<RecentAnalysisRow>> GetRecentAsync(int limit, CancellationToken ct = default);
}

public record DashboardCounts(
    int TotalPatients,
    int Pending,
    int Running,
    int Completed,
    int Failed);

public record RecentAnalysisRow(
    Guid Id,
    string PatientFirstName,
    string PatientLastName,
    string Status,
    int? NascetRight,
    int? NascetLeft,
    string? Recommendation,
    DateTime? CompletedAt);
