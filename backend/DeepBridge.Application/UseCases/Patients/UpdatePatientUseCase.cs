using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Patients;

public class UpdatePatientUseCase(
    IPatientQueryRepository query,
    IPatientCommandRepository command,
    ILogger<UpdatePatientUseCase> logger)
{
    public async Task<(PatientDto? Result, string? Error)> ExecuteAsync(Guid id, UpdatePatientRequest req, CancellationToken ct = default)
    {
        var patient = await query.GetByIdAsync(id, ct);
        if (patient is null) return (null, null);

        DateOnly? dob = null;
        if (req.DateOfBirth is not null)
        {
            if (!DateOnly.TryParseExact(req.DateOfBirth, "yyyy-MM-dd", out var parsed))
            {
                logger.LogWarning("Mise à jour patient {PatientId} refusée — format de date invalide : {Date}", id, req.DateOfBirth);
                return (null, Messages.Patient.InvalidDateFormat(req.DateOfBirth));
            }
            dob = parsed;
        }

        patient.Update(req.FirstName, req.LastName, req.MedicalRecordNumber, dob, req.Sex, req.Symptomatic, req.RiskFactors, req.Notes, req.Email);
        await command.UpdateAsync(patient, ct);
        logger.LogInformation("Patient mis à jour : {PatientId}", id);
        return (PatientDto.FromEntity(patient), null);
    }
}
