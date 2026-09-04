using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Application.UseCases.Analyses;

public class CompareAnalysesUseCase(IAnalysisQueryRepository query)
{
    public async Task<(AnalysisComparisonDto? Result, string? Error)> ExecuteAsync(
        Guid baseId, Guid finetunedId, CancellationToken ct = default)
    {
        var baseAnalysis      = await query.GetByIdAsync(baseId, ct);
        var finetunedAnalysis = await query.GetByIdAsync(finetunedId, ct);

        if (baseAnalysis is null)      return (null, $"Analyse de base {baseId} introuvable.");
        if (finetunedAnalysis is null) return (null, $"Analyse finetuned {finetunedId} introuvable.");
        if (baseAnalysis.PatientId != finetunedAnalysis.PatientId)
            return (null, "Les deux analyses doivent appartenir au même patient.");

        return (new AnalysisComparisonDto(
            baseId.ToString(),
            finetunedId.ToString(),
            baseAnalysis.PatientId.ToString(),
            Compare(baseAnalysis.RightCarotid, finetunedAnalysis.RightCarotid),
            Compare(baseAnalysis.LeftCarotid,  finetunedAnalysis.LeftCarotid),
            baseAnalysis.Recommendation,
            finetunedAnalysis.Recommendation,
            baseAnalysis.Recommendation != finetunedAnalysis.Recommendation,
            baseAnalysis.SuccessProbability,
            finetunedAnalysis.SuccessProbability), null);
    }

    private static StenosisComparisonDto? Compare(StenosisResult? b, StenosisResult? f)
    {
        if (b is null && f is null) return null;
        return new StenosisComparisonDto(
            b?.NascetPercent, f?.NascetPercent,
            b is not null && f is not null ? f.NascetPercent - b.NascetPercent : null,
            b?.Severity, f?.Severity,
            b?.Severity != f?.Severity);
    }
}
