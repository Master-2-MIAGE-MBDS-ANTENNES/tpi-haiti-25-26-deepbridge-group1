using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

/// <summary>
/// Dit si la segmentation interactive est utilisable. Port distinct de
/// <see cref="IAnalysisEngine"/> : mesurer une série et savoir si MedSAM2 est installé
/// sont deux questions, et le second doit répondre vite même quand le premier travaille.
/// </summary>
public interface ISegmentationStatusProvider
{
    Task<SegmentationStatusDto> GetStatusAsync(CancellationToken ct = default);
}
