using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Patients;

public class DeletePatientUseCase(
    IPatientQueryRepository query,
    IPatientCommandRepository command,
    ILogger<DeletePatientUseCase> logger)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await query.GetByIdAsync(id, ct);
        if (patient is null) return false;
        await command.DeleteAsync(patient, ct);
        logger.LogInformation("Patient supprimé (soft) : {PatientId} (MRN={Mrn})", id, patient.MedicalRecordNumber);
        return true;
    }
}
