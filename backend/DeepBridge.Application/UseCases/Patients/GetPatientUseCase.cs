using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class GetPatientUseCase(IPatientQueryRepository repo, ICurrentUserService currentUser)
{
    public async Task<PatientDto?> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await repo.GetByIdAsync(id, ct);
        if (patient is null) return null;

        if (!currentUser.IsAdmin && patient.CreatedBy != currentUser.UserId)
            return null;

        return PatientDto.FromEntity(patient);
    }
}
