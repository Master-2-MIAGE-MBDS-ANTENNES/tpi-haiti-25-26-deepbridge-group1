using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class GetPatientUseCase(IPatientQueryRepository repo)
{
    public async Task<PatientDto?> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await repo.GetByIdAsync(id, ct);
        return patient is null ? null : PatientDto.FromEntity(patient);
    }
}
