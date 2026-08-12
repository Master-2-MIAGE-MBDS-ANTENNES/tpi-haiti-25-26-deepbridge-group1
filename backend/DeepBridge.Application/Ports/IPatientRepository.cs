using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IPatientRepository
{
    Task<IReadOnlyList<Patient>> GetAllAsync(string? search, int skip, int limit, CancellationToken ct = default);
    Task<Patient?> GetByIdAsync(Guid id, CancellationToken ct = default);
    Task<bool> ExistsByMedicalRecordNumberAsync(string mrn, CancellationToken ct = default);
    Task AddAsync(Patient patient, CancellationToken ct = default);
    Task UpdateAsync(Patient patient, CancellationToken ct = default);
    Task DeleteAsync(Patient patient, CancellationToken ct = default);
}
