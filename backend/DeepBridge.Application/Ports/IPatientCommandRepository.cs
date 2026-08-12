using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IPatientCommandRepository
{
    Task AddAsync(Patient patient, CancellationToken ct = default);
    Task UpdateAsync(Patient patient, CancellationToken ct = default);
    Task DeleteAsync(Patient patient, CancellationToken ct = default);
}
