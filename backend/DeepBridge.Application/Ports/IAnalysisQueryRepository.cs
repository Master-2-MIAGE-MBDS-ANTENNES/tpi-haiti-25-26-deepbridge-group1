using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.Ports;

public interface IAnalysisQueryRepository
{
    Task<IReadOnlyList<Analysis>> GetByPatientIdAsync(Guid patientId, AnalysisStatus? status = null, CancellationToken ct = default);
    Task<Analysis?> GetByIdAsync(Guid id, CancellationToken ct = default);
    Task<IReadOnlyList<Analysis>> GetIncompleteAsync(CancellationToken ct = default);
    Task<IReadOnlyList<Analysis>> GetByFiltersAsync(
        Guid? patientId, AnalysisStatus? status,
        DateTime? from, DateTime? to,
        CancellationToken ct = default);
}
