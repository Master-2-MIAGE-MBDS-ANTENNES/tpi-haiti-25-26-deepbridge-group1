using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class UpdateAnalysisSurgicalDataUseCase(
    IAnalysisQueryRepository query,
    IAnalysisCommandRepository command,
    IPatientQueryRepository patientQuery,
    ICurrentUserService currentUser)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(
        Guid id, SurgicalDataRequest req, CancellationToken ct = default)
    {
        var analysis = await query.GetByIdAsync(id, ct);
        if (analysis is null) return (null, Messages.Analysis.NotFound);

        if (!currentUser.IsAdmin)
        {
            var patient = await patientQuery.GetByIdAsync(analysis.PatientId, ct);
            if (patient?.CreatedBy != currentUser.UserId)
                return (null, Messages.Analysis.NotFound);
        }

        DateOnly? interventionDate = null;
        if (req.InterventionDate is not null &&
            DateOnly.TryParseExact(req.InterventionDate, "yyyy-MM-dd", null,
                System.Globalization.DateTimeStyles.None, out var d))
            interventionDate = d;

        SurgicalTechnique? technique = null;
        if (req.SurgicalTechnique is not null &&
            Enum.TryParse<SurgicalTechnique>(req.SurgicalTechnique, true, out var t))
            technique = t;

        TimeOnly? startTime = null, endTime = null;
        if (req.SurgeryStartTime is not null &&
            TimeOnly.TryParseExact(req.SurgeryStartTime, "HH:mm", null,
                System.Globalization.DateTimeStyles.None, out var st))
            startTime = st;
        if (req.SurgeryEndTime is not null &&
            TimeOnly.TryParseExact(req.SurgeryEndTime, "HH:mm", null,
                System.Globalization.DateTimeStyles.None, out var et))
            endTime = et;

        analysis.SetSurgicalData(
            interventionDate, technique,
            req.ShuntUsed, req.Arteriography, req.ReIntervention,
            req.Anomaly, req.AnomalyNote,
            req.NeurologicalComplication, req.AitAvc, req.CardiacComplication,
            req.ComplicationAt30Days,
            startTime, endTime, req.ClampingDurationMinutes,
            req.Hematoma, req.ProcedureCodes, req.SurgeryComments);

        await command.UpdateAsync(analysis, ct);
        return (AnalysisDto.FromEntity(analysis), null);
    }
}
