using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Analyses;

public class GetAnalysisUseCase(IAnalysisQueryRepository repo)
{
    public async Task<AnalysisDto?> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var analysis = await repo.GetByIdAsync(id, ct);
        return analysis is null ? null : AnalysisDto.FromEntity(analysis);
    }
}
