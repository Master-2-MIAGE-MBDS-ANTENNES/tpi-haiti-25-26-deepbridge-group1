using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.DTOs;

public record PatientDto(
    string Id,
    string FirstName,
    string LastName,
    string? DateOfBirth,
    string Sex,
    string MedicalRecordNumber,
    bool Symptomatic,
    List<string> RiskFactors,
    string Notes,
    string? Email,
    string CreatedAt,
    string UpdatedAt)
{
    public static PatientDto FromEntity(Patient p) => new(
        p.Id.ToString(),
        p.FirstName,
        p.LastName,
        p.DateOfBirth?.ToString("yyyy-MM-dd"),
        p.Sex,
        p.MedicalRecordNumber,
        p.Symptomatic,
        p.RiskFactors,
        p.Notes,
        p.Email,
        p.CreatedAt.ToString("O"),
        p.UpdatedAt.ToString("O")
    );
}

public record DicomUploadResponse(string DicomPath, string FileName, long SizeBytes);

public record CreatePatientRequest(
    string FirstName,
    string LastName,
    string MedicalRecordNumber,
    string? DateOfBirth,
    string? Sex,
    bool? Symptomatic,
    List<string>? RiskFactors,
    string? Notes,
    string? Email);

public record UpdatePatientRequest(
    string? FirstName,
    string? LastName,
    string? MedicalRecordNumber,
    string? DateOfBirth,
    string? Sex,
    bool? Symptomatic,
    List<string>? RiskFactors,
    string? Notes,
    string? Email);
