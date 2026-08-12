using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class DeletePatientUseCase(IPatientRepository repo)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await repo.GetByIdAsync(id, ct);
        if (patient is null) return false;
        await repo.DeleteAsync(patient, ct);
        return true;
    }
}
