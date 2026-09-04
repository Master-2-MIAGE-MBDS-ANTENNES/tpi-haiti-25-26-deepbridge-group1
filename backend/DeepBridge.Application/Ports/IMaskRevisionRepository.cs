using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IMaskRevisionQueryRepository
{
    Task<IReadOnlyList<MaskRevision>> GetByAnalysisIdAsync(Guid analysisId, CancellationToken ct = default);
    Task<int> CountByAnalysisIdAsync(Guid analysisId, CancellationToken ct = default);
}

public interface IMaskRevisionCommandRepository
{
    Task AddAsync(MaskRevision revision, CancellationToken ct = default);
}
