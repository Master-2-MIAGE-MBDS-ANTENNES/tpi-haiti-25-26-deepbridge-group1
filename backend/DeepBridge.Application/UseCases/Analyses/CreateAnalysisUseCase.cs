using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.UseCases.Analyses;

public class CreateAnalysisUseCase(IAnalysisRepository analysisRepo, IPatientRepository patientRepo)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(CreateAnalysisRequest req, CancellationToken ct = default)
    {
        if (!Guid.TryParse(req.PatientId, out var patientId))
            return (null, "Invalid PatientId format.");

        var patient = await patientRepo.GetByIdAsync(patientId, ct);
        if (patient is null)
            return (null, $"Patient '{req.PatientId}' not found.");

        var analysis = Analysis.Create(patientId, req.DicomPath);
        await analysisRepo.AddAsync(analysis, ct);
        return (AnalysisDto.FromEntity(analysis), null);
    }
}
