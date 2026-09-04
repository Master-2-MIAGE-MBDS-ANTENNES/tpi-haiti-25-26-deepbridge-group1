using DeepBridge.Application.Ports;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Application.UseCases.Patients;

public class DeletePatientUseCase(
    IPatientQueryRepository query,
    IPatientCommandRepository command,
    IAnalysisQueryRepository analysisQuery,
    IAnalysisCommandRepository analysisCommand,
    IFileStorageService storage,
    ILogger<DeletePatientUseCase> logger)
{
    public async Task<bool> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var patient = await query.GetByIdAsync(id, ct);
        if (patient is null) return false;

        var analyses = await analysisQuery.GetByPatientIdAsync(id, ct: ct);
        foreach (var analysis in analyses)
        {
            await analysisCommand.DeleteAsync(analysis, ct);
            await storage.DeleteAnalysisOutputsAsync(analysis.Id, ct);
        }

        await storage.DeletePatientDicomAsync(id, ct);
        await command.DeleteAsync(patient, ct);

        logger.LogInformation(
            "Patient supprimé (soft) : {PatientId} (MRN={Mrn}), {AnalysisCount} analyse(s) et fichiers nettoyés",
            id, patient.MedicalRecordNumber, analyses.Count);

        return true;
    }
}
