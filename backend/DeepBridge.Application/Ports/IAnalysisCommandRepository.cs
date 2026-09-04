using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IAnalysisCommandRepository
{
    Task AddAsync(Analysis analysis, CancellationToken ct = default);
    Task UpdateAsync(Analysis analysis, CancellationToken ct = default);
    Task DeleteAsync(Analysis analysis, CancellationToken ct = default);
}
