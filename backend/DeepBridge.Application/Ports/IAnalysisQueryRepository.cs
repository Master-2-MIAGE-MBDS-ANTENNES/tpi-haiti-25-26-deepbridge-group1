using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IAnalysisQueryRepository
{
    Task<IReadOnlyList<Analysis>> GetByPatientIdAsync(Guid patientId, CancellationToken ct = default);
    Task<Analysis?> GetByIdAsync(Guid id, CancellationToken ct = default);
    Task<IReadOnlyList<Analysis>> GetIncompleteAsync(CancellationToken ct = default);
}
