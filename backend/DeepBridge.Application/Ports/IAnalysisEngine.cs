using DeepBridge.Application.DTOs;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.Ports;

public interface IAnalysisEngine
{
    Task<AnalysisEngineResult> AnalyzeAsync(
        Guid analysisId,
        string dicomPath,
        ModelVariant modelVariant,
        CancellationToken ct = default);
}
