using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.UseCases.Patients;

public class CreatePatientUseCase(IPatientQueryRepository query, IPatientCommandRepository command)
{
    public async Task<(PatientDto? Result, string? Error)> ExecuteAsync(CreatePatientRequest req, CancellationToken ct = default)
    {
        if (await query.ExistsByMedicalRecordNumberAsync(req.MedicalRecordNumber, ct))
            return (null, $"Medical record number '{req.MedicalRecordNumber}' already exists.");

        DateOnly? dob = req.DateOfBirth is not null
            ? DateOnly.ParseExact(req.DateOfBirth, "yyyy-MM-dd")
            : null;

        var patient = Patient.Create(
            req.FirstName,
            req.LastName,
            req.MedicalRecordNumber,
            dob,
            req.Sex ?? "M",
            req.Symptomatic ?? false,
            req.RiskFactors,
            req.Notes ?? string.Empty,
            req.Email);

        await command.AddAsync(patient, ct);
        return (PatientDto.FromEntity(patient), null);
    }
}
