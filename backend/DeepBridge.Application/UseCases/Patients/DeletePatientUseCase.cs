using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Patients;

public class DeletePatientUseCase(IPatientQueryRepository query, IPatientCommandRepository command)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await query.GetByIdAsync(id, ct);
        if (patient is null) return false;
        await command.DeleteAsync(patient, ct);
        return true;
    }
}
