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
    IAnalysisQueryRepository analysisQuery,
    ICurrentUserService currentUser,
    ILogger<CreateAnalysisUseCase> logger)
{
    public async Task<(AnalysisDto? Result, bool IsNew, string? Error)> ExecuteAsync(CreateAnalysisRequest req, CancellationToken ct = default)
    {
        if (!Guid.TryParse(req.PatientId, out var patientId))
        {
            logger.LogWarning("Création analyse refusée — PatientId invalide : {PatientId}", req.PatientId);
            return (null, false, "Invalid PatientId format.");
        }

        if (!Enum.TryParse<ModelVariant>(req.ModelVariant, true, out var modelVariant))
        {
            logger.LogWarning("Création analyse refusée — ModelVariant invalide : {Variant}", req.ModelVariant);
            return (null, false, $"Invalid ModelVariant '{req.ModelVariant}'. Expected: base or finetuned.");
        }

        var patient = await patientQuery.GetByIdAsync(patientId, ct);
        if (patient is null)
        {
            logger.LogWarning("Création analyse refusée — patient introuvable : {PatientId}", patientId);
            return (null, false, $"Patient '{req.PatientId}' not found.");
        }

        // Isolation : un médecin ne peut analyser que ses propres patients
        if (!currentUser.IsAdmin && patient.CreatedBy != currentUser.UserId)
        {
            logger.LogWarning("Création analyse refusée — accès interdit au patient {PatientId} par {UserId}", patientId, currentUser.UserId);
            return (null, false, $"Patient '{req.PatientId}' not found.");
        }

        if (!await storage.ExistsAsync(req.DicomPath, ct))
        {
            logger.LogWarning("Création analyse refusée — DICOM introuvable : {DicomPath}", req.DicomPath);
            return (null, false, $"Le fichier DICOM '{req.DicomPath}' est introuvable. Uploadez le fichier avant de lancer l'analyse.");
        }

        // Idempotence : si une analyse pending/running existe déjà pour ce patient + ce chemin DICOM,
        // la retourner sans la re-enregistrer NI la re-enqueuer — elle est déjà en cours.
        var existing = await analysisQuery.GetByPatientIdAsync(patientId, ct: ct);
        var duplicate = existing.FirstOrDefault(a =>
            a.DicomPath == req.DicomPath &&
            (a.Status == AnalysisStatus.Pending || a.Status == AnalysisStatus.Running));
        if (duplicate is not null)
        {
            logger.LogInformation("Analyse dupliquée détectée pour patient {PatientId} + {DicomPath} — retour de l'existante {AnalysisId}",
                patientId, req.DicomPath, duplicate.Id);
            return (AnalysisDto.FromEntity(duplicate), false, null);
        }

        var analysis = Analysis.Create(patientId, req.DicomPath, modelVariant);
        await analysisCmd.AddAsync(analysis, ct);
        logger.LogInformation("[AUDIT] Analyse créée — Id={AnalysisId} patient={PatientId} variant={Variant} par {UserId} ({UserName})",
            analysis.Id, patientId, modelVariant, currentUser.UserId, currentUser.UserName);
        return (AnalysisDto.FromEntity(analysis), true, null);
    }
}
