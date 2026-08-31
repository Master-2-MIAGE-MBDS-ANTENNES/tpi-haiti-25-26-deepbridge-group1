using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

/// <summary>
/// Relais vers <c>POST /segment/prompt</c> du worker ML.
///
/// Le .NET ne segmente pas lui-même : il transmet l'invite au worker qui tient MedSAM2
/// et rend le masque d'une seule coupe, encodé en RLE.
/// </summary>
public interface ISegmentationPrompter
{
    Task<SegmentPromptResponseDto> PromptAsync(SegmentPromptRequestDto request, CancellationToken ct = default);
}
