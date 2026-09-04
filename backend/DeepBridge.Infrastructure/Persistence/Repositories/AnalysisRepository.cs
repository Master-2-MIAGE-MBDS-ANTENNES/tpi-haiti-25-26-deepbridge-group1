using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class AnalysisRepository(AppDbContext db) : IAnalysisQueryRepository, IAnalysisCommandRepository
{
    public async Task<IReadOnlyList<Analysis>> GetByPatientIdAsync(Guid patientId, AnalysisStatus? status = null, CancellationToken ct = default) =>
        await db.Analyses
            .Where(a => a.PatientId == patientId && (status == null || a.Status == status))
            .OrderByDescending(a => a.CreatedAt)
            .ToListAsync(ct);

    public Task<Analysis?> GetByIdAsync(Guid id, CancellationToken ct = default) =>
        db.Analyses.FirstOrDefaultAsync(a => a.Id == id, ct);

    public async Task<IReadOnlyList<Analysis>> GetIncompleteAsync(CancellationToken ct = default) =>
        await db.Analyses
            .Where(a => a.Status == AnalysisStatus.Pending || a.Status == AnalysisStatus.Running)
            .ToListAsync(ct);

    public async Task<IReadOnlyList<Analysis>> GetByFiltersAsync(
        Guid? patientId, AnalysisStatus? status,
        DateTime? from, DateTime? to,
        CancellationToken ct = default) =>
        await db.Analyses
            .Where(a => (patientId == null || a.PatientId == patientId)
                     && (status    == null || a.Status    == status)
                     && (from      == null || a.CreatedAt >= from)
                     && (to        == null || a.CreatedAt <= to))
            .OrderByDescending(a => a.CreatedAt)
            .ToListAsync(ct);

    public async Task AddAsync(Analysis analysis, CancellationToken ct = default)
    {
        await db.Analyses.AddAsync(analysis, ct);
        await db.SaveChangesAsync(ct);
    }

    public async Task UpdateAsync(Analysis analysis, CancellationToken ct = default)
    {
        db.Analyses.Update(analysis);
        await db.SaveChangesAsync(ct);
    }

    public async Task DeleteAsync(Analysis analysis, CancellationToken ct = default)
    {
        analysis.SoftDelete();
        db.Analyses.Update(analysis);
        await db.SaveChangesAsync(ct);
    }
}
