using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class GetPatientsUseCase(IPatientQueryRepository repo, ICurrentUserService currentUser)
{
    public async Task<(IReadOnlyList<PatientDto> Items, int Total)> ExecuteAsync(string? search, int skip, int limit, CancellationToken ct = default)
    {
        var userId   = currentUser.IsAdmin ? null : currentUser.UserId;
        var total    = await repo.CountAsync(search, userId, ct);
        var patients = await repo.GetAllAsync(search, skip, limit, userId, ct);
        return (patients.Select(PatientDto.FromEntity).ToList(), total);
    }
}
