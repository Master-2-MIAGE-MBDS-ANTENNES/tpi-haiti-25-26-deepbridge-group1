using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

public interface IAnalysisEngine
{
    Task<AnalysisEngineResult> AnalyzeAsync(Guid analysisId, string dicomPath, CancellationToken ct = default);
}
