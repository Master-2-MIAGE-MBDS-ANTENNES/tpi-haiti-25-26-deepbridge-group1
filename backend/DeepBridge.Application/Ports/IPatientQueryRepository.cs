using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IPatientQueryRepository
{
    Task<IReadOnlyList<Patient>> GetAllAsync(string? search, int skip, int limit, string? userId = null, CancellationToken ct = default);
    Task<int> CountAsync(string? search, string? userId = null, CancellationToken ct = default);
    Task<Patient?> GetByIdAsync(Guid id, CancellationToken ct = default);
    Task<bool> ExistsByMedicalRecordNumberAsync(string mrn, CancellationToken ct = default);
}
