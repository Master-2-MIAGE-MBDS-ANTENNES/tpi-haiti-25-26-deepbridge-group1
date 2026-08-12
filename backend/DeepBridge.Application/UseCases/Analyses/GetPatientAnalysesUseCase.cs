using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Analyses;

public class GetPatientAnalysesUseCase(IAnalysisQueryRepository repo)
{
    public async Task<IReadOnlyList<AnalysisDto>> ExecuteAsync(Guid patientId, CancellationToken ct = default)
    {
        var analyses = await repo.GetByPatientIdAsync(patientId, ct);
        return analyses.Select(AnalysisDto.FromEntity).ToList();
    }
}
