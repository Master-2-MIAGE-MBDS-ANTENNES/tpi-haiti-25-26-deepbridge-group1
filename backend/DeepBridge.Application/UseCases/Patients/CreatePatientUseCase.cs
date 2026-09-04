using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Patients;

public class CreatePatientUseCase(
    IPatientQueryRepository query,
    IPatientCommandRepository command,
    ICurrentUserService currentUser,
    ILogger<CreatePatientUseCase> logger)
{
    public async Task<(PatientDto? Result, string? Error)> ExecuteAsync(CreatePatientRequest req, CancellationToken ct = default)
    {
        if (await query.ExistsByMedicalRecordNumberAsync(req.MedicalRecordNumber, ct))
        {
            logger.LogWarning("Création patient refusée — MRN déjà existant : {Mrn}", req.MedicalRecordNumber);
            return (null, Messages.Patient.MrnAlreadyExists(req.MedicalRecordNumber));
        }

        DateOnly? dob = null;
        if (req.DateOfBirth is not null)
        {
            if (!DateOnly.TryParseExact(req.DateOfBirth, "yyyy-MM-dd", out var parsed))
            {
                logger.LogWarning("Création patient refusée — format de date invalide : {Date}", req.DateOfBirth);
                return (null, Messages.Patient.InvalidDateFormat(req.DateOfBirth));
            }
            dob = parsed;
        }

        var patient = Patient.Create(
            req.FirstName,
            req.LastName,
            req.MedicalRecordNumber,
            dob,
            req.Sex ?? "M",
            req.Symptomatic ?? false,
            req.RiskFactors,
            req.Notes ?? string.Empty,
            req.Email,
            createdBy: currentUser.UserId);

        await command.AddAsync(patient, ct);
        logger.LogInformation("[AUDIT] Patient créé — Id={PatientId} MRN={Mrn} par {UserId} ({UserName})",
            patient.Id, patient.MedicalRecordNumber, currentUser.UserId, currentUser.UserName);
        return (PatientDto.FromEntity(patient), null);
    }
}
