using DeepBridge.Application.DTOs;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.Ports;

public interface IAnalysisEngine
{
    /// <param name="patientId">
    /// Le worker en a besoin pour composer <c>/data/outputs/{patientId}/analyses/{analysisId}/</c>,
    /// la hiérarchie que relit <c>AnalysisOutputEndpoints</c>. Sans lui, il mesure mais
    /// n'écrit aucun lot de sorties.
    /// </param>
    Task<AnalysisEngineResult> AnalyzeAsync(
        Guid analysisId,
        Guid patientId,
        string dicomPath,
        ModelVariant modelVariant,
        CancellationToken ct = default);
}
