using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Application.UseCases.Analyses;

public class PatchAnalysisUseCase(
    IAnalysisQueryRepository query,
    IAnalysisCommandRepository command,
    IPatientQueryRepository patientQuery,
    ICurrentUserService currentUser)
{
    public async Task<(AnalysisDto? Result, string? Error)> ExecuteAsync(
        Guid id, PatchAnalysisRequest req, CancellationToken ct = default)
    {
        var analysis = await query.GetByIdAsync(id, ct);
        if (analysis is null) return (null, Messages.Analysis.NotFound);

        if (!currentUser.IsAdmin)
        {
            var patient = await patientQuery.GetByIdAsync(analysis.PatientId, ct);
            if (patient?.CreatedBy != currentUser.UserId)
                return (null, Messages.Analysis.NotFound);
        }

        var right = ToStenosisResult(req.RightCarotid, analysis.RightCarotid);
        var left  = ToStenosisResult(req.LeftCarotid,  analysis.LeftCarotid);

        analysis.PatchResults(right, left, req.Recommendation, req.RecommendationRationale);
        await command.UpdateAsync(analysis, ct);
        return (AnalysisDto.FromEntity(analysis), null);
    }

    private static StenosisResult? ToStenosisResult(PatchStenosisRequest? patch, StenosisResult? current)
    {
        if (patch is null) return null;
        // Merge: patch fields override existing, existing fills nulls
        return new StenosisResult(
            patch.DStenosis      ?? current?.DStenosis      ?? 0,
            patch.DDistal        ?? current?.DDistal        ?? 0,
            patch.DBulb          ?? current?.DBulb          ?? 0,
            patch.NascetPercent  ?? current?.NascetPercent  ?? 0,
            patch.EcstPercent    ?? current?.EcstPercent    ?? 0,
            patch.Severity       ?? current?.Severity       ?? string.Empty);
    }
}
