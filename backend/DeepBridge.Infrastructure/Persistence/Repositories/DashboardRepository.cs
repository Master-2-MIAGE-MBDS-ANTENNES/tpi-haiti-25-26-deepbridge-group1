using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class DashboardRepository(AppDbContext db) : IDashboardRepository
{
    public async Task<DashboardCounts> GetCountsAsync(CancellationToken ct = default)
    {
        var totalPatients = await db.Patients
            .CountAsync(p => p.DeletedAt == null, ct);

        var statusCounts = await db.Analyses
            .Where(a => a.DeletedAt == null)
            .GroupBy(a => a.Status)
            .Select(g => new { Status = g.Key, Count = g.Count() })
            .ToListAsync(ct);

        return new DashboardCounts(
            TotalPatients: totalPatients,
            Pending:   statusCounts.FirstOrDefault(x => x.Status == AnalysisStatus.Pending)?.Count   ?? 0,
            Running:   statusCounts.FirstOrDefault(x => x.Status == AnalysisStatus.Running)?.Count   ?? 0,
            Completed: statusCounts.FirstOrDefault(x => x.Status == AnalysisStatus.Completed)?.Count ?? 0,
            Failed:    statusCounts.FirstOrDefault(x => x.Status == AnalysisStatus.Failed)?.Count    ?? 0);
    }

    public async Task<double?> GetAvgCompletionTimeSecondsAsync(CancellationToken ct = default)
    {
        var rows = await db.Analyses
            .Where(a => a.DeletedAt == null
                     && a.Status == AnalysisStatus.Completed
                     && a.CompletedAt != null)
            .Select(a => new { a.CreatedAt, a.CompletedAt })
            .ToListAsync(ct);

        if (rows.Count == 0) return null;

        return rows.Average(r => (r.CompletedAt!.Value - r.CreatedAt).TotalSeconds);
    }

    public async Task<IReadOnlyList<(DateOnly Date, int Total, int Completed, int Failed)>> GetDailyTrendsAsync(
        DateTime from, DateTime to, CancellationToken ct = default)
    {
        var rows = await db.Analyses
            .Where(a => a.DeletedAt == null && a.CreatedAt >= from && a.CreatedAt <= to)
            .Select(a => new { a.CreatedAt, a.Status })
            .ToListAsync(ct);

        return rows
            .GroupBy(r => DateOnly.FromDateTime(r.CreatedAt))
            .Select(g => (
                Date:      g.Key,
                Total:     g.Count(),
                Completed: g.Count(r => r.Status == AnalysisStatus.Completed),
                Failed:    g.Count(r => r.Status == AnalysisStatus.Failed)))
            .OrderBy(x => x.Date)
            .ToList();
    }

    public async Task<IReadOnlyList<Analysis>> GetCompletedWithStenosisAsync(CancellationToken ct = default) =>
        await db.Analyses
            .Where(a => a.DeletedAt == null
                     && a.Status == AnalysisStatus.Completed
                     && (a.RightCarotid != null || a.LeftCarotid != null))
            .ToListAsync(ct);

    public async Task<IReadOnlyList<RecentAnalysisRow>> GetRecentAsync(int limit, CancellationToken ct = default)
    {
        var rows = await db.Analyses
            .Where(a => a.DeletedAt == null)
            .OrderByDescending(a => a.CreatedAt)
            .Take(limit)
            .Join(db.Patients.Where(p => p.DeletedAt == null),
                  a => a.PatientId,
                  p => p.Id,
                  (a, p) => new RecentAnalysisRow(
                      a.Id,
                      p.FirstName,
                      p.LastName,
                      a.Status.ToString().ToLowerInvariant(),
                      a.RightCarotid != null ? (int?)a.RightCarotid.NascetPercent : null,
                      a.LeftCarotid  != null ? (int?)a.LeftCarotid.NascetPercent  : null,
                      a.Recommendation,
                      a.CompletedAt))
            .ToListAsync(ct);

        return rows;
    }
}
