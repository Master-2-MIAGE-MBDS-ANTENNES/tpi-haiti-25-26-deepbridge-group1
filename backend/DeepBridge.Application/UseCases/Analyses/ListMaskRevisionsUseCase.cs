using System.Text.Json;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Analyses;

public class ListMaskRevisionsUseCase(
    IAnalysisQueryRepository analyses,
    IMaskRevisionQueryRepository revisions)
{
    public async Task<(IReadOnlyList<MaskRevisionDto>? Result, string? Error)> ExecuteAsync(
        Guid analysisId, CancellationToken ct = default)
    {
        if (await analyses.GetByIdAsync(analysisId, ct) is null)
            return (null, Common.Messages.Analysis.NotFound);

        var entities = await revisions.GetByAnalysisIdAsync(analysisId, ct);
        var dtos = entities.Select(r => new MaskRevisionDto
        {
            Revision     = r.RevisionNumber,
            File         = r.FileName,
            Author       = r.Author,
            CreatedAt    = r.CreatedAt.ToString("O"),
            Measurements = JsonSerializer.Deserialize<Dictionary<string, MaskRevisionSide>>(
                               r.MeasurementsJson,
                               (JsonSerializerOptions?)null) ?? [],
        }).ToList();

        return (dtos, null);
    }
}
