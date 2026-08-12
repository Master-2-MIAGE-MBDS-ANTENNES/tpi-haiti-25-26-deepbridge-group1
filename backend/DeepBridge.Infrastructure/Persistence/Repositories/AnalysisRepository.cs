using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class AnalysisRepository(AppDbContext db) : IAnalysisQueryRepository, IAnalysisCommandRepository
{
    public async Task<IReadOnlyList<Analysis>> GetByPatientIdAsync(Guid patientId, CancellationToken ct = default) =>
        await db.Analyses
            .Where(a => a.PatientId == patientId)
            .OrderByDescending(a => a.CreatedAt)
            .ToListAsync(ct);

    public Task<Analysis?> GetByIdAsync(Guid id, CancellationToken ct = default) =>
        db.Analyses.FirstOrDefaultAsync(a => a.Id == id, ct);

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
}
