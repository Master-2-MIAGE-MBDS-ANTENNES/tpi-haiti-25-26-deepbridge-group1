using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class MaskRevisionRepository(AppDbContext db) : IMaskRevisionQueryRepository, IMaskRevisionCommandRepository
{
    public async Task<IReadOnlyList<MaskRevision>> GetByAnalysisIdAsync(Guid analysisId, CancellationToken ct = default) =>
        await db.MaskRevisions
            .Where(r => r.AnalysisId == analysisId)
            .OrderBy(r => r.RevisionNumber)
            .ToListAsync(ct);

    public Task<int> CountByAnalysisIdAsync(Guid analysisId, CancellationToken ct = default) =>
        db.MaskRevisions.CountAsync(r => r.AnalysisId == analysisId, ct);

    public async Task AddAsync(MaskRevision revision, CancellationToken ct = default)
    {
        await db.MaskRevisions.AddAsync(revision, ct);
        await db.SaveChangesAsync(ct);
    }
}
