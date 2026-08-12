using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IAnalysisRepository
{
    Task<IReadOnlyList<Analysis>> GetByPatientIdAsync(Guid patientId, CancellationToken ct = default);
    Task<Analysis?> GetByIdAsync(Guid id, CancellationToken ct = default);
    Task AddAsync(Analysis analysis, CancellationToken ct = default);
    Task UpdateAsync(Analysis analysis, CancellationToken ct = default);
}
