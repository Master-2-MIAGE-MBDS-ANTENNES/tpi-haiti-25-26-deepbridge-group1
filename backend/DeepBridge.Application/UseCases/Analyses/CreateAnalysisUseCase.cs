using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class CreateAnalysisUseCase(IAnalysisCommandRepository analysisCmd, IPatientQueryRepository patientQuery)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(CreateAnalysisRequest req, CancellationToken ct = default)
    {
        if (!Guid.TryParse(req.PatientId, out var patientId))
            return (null, "Invalid PatientId format.");

        if (!Enum.TryParse<ModelVariant>(req.ModelVariant, true, out var modelVariant))
            return (null, $"Invalid ModelVariant '{req.ModelVariant}'. Expected: base or finetuned.");

        var patient = await patientQuery.GetByIdAsync(patientId, ct);
        if (patient is null)
            return (null, $"Patient '{req.PatientId}' not found.");

        var analysis = Analysis.Create(patientId, req.DicomPath, modelVariant);
        await analysisCmd.AddAsync(analysis, ct);
        return (AnalysisDto.FromEntity(analysis), null);
    }
}
