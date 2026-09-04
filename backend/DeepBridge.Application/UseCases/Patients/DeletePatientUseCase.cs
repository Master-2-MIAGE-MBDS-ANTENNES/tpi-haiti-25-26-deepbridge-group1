using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Patients;

public class DeletePatientUseCase(
    IPatientQueryRepository query,
    IPatientCommandRepository command,
    IAnalysisQueryRepository analysisQuery,
    IAnalysisCommandRepository analysisCommand,
    IFileStorageService storage,
    ICurrentUserService currentUser,
    ILogger<DeletePatientUseCase> logger)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await query.GetByIdAsync(id, ct);
        if (patient is null) return false;

        if (!currentUser.IsAdmin && patient.CreatedBy != currentUser.UserId)
            return false;

        var analyses = await analysisQuery.GetByPatientIdAsync(id, ct: ct);
        foreach (var analysis in analyses)
        {
            await analysisCommand.DeleteAsync(analysis, ct);
            await storage.DeleteAnalysisOutputsAsync(analysis.Id, ct);
        }

        await storage.DeletePatientDicomAsync(id, ct);
        await command.DeleteAsync(patient, ct);

        logger.LogInformation(
            "[AUDIT] Patient supprimé (soft) — Id={PatientId} MRN={Mrn} par {UserId} ({UserName}), {AnalysisCount} analyse(s) et fichiers nettoyés",
            id, patient.MedicalRecordNumber, currentUser.UserId, currentUser.UserName, analyses.Count);

        foreach (var ev in patient.DomainEvents)
            logger.LogInformation("[DOMAIN_EVENT] {EventType} — {Event}", ev.GetType().Name, ev);
        patient.ClearDomainEvents();

        return true;
    }
}
