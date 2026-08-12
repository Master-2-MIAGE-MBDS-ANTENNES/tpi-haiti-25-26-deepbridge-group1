using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class GetPatientsUseCase(IPatientQueryRepository repo)
{
    public async Task<IReadOnlyList<PatientDto>> ExecuteAsync(string? search, int skip, int limit, CancellationToken ct = default)
    {
        var patients = await repo.GetAllAsync(search, skip, limit, ct);
        return patients.Select(PatientDto.FromEntity).ToList();
    }
}
