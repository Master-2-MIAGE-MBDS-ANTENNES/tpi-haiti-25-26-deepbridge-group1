using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Analyses;

public class CreateAnalysisUseCase(
    IAnalysisCommandRepository analysisCmd,
    IPatientQueryRepository patientQuery,
    IFileStorageService storage,
    ILogger<CreateAnalysisUseCase> logger)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(CreateAnalysisRequest req, CancellationToken ct = default)
    {
        if (!Guid.TryParse(req.PatientId, out var patientId))
        {
            logger.LogWarning("Création analyse refusée — PatientId invalide : {PatientId}", req.PatientId);
            return (null, "Invalid PatientId format.");
        }

        if (!Enum.TryParse<ModelVariant>(req.ModelVariant, true, out var modelVariant))
        {
            logger.LogWarning("Création analyse refusée — ModelVariant invalide : {Variant}", req.ModelVariant);
            return (null, $"Invalid ModelVariant '{req.ModelVariant}'. Expected: base or finetuned.");
        }

        var patient = await patientQuery.GetByIdAsync(patientId, ct);
        if (patient is null)
        {
            logger.LogWarning("Création analyse refusée — patient introuvable : {PatientId}", patientId);
            return (null, $"Patient '{req.PatientId}' not found.");
        }

        if (!await storage.ExistsAsync(req.DicomPath, ct))
        {
            logger.LogWarning("Création analyse refusée — DICOM introuvable : {DicomPath}", req.DicomPath);
            return (null, $"Le fichier DICOM '{req.DicomPath}' est introuvable. Uploadez le fichier avant de lancer l'analyse.");
        }

        var analysis = Analysis.Create(patientId, req.DicomPath, modelVariant);
        await analysisCmd.AddAsync(analysis, ct);
        logger.LogInformation("Analyse créée : {AnalysisId} (patient={PatientId}, variant={Variant})",
            analysis.Id, patientId, modelVariant);
        return (AnalysisDto.FromEntity(analysis), null);
    }
}
