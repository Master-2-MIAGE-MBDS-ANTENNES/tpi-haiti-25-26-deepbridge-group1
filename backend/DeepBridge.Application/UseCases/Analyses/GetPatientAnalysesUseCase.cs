using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class GetPatientAnalysesUseCase(IAnalysisQueryRepository repo)
{
    public async Task<IReadOnlyList<AnalysisDto>> ExecuteAsync(Guid patientId, AnalysisStatus? status = null, CancellationToken ct = default)
    {
        var analyses = await repo.GetByPatientIdAsync(patientId, status, ct);
        return analyses.Select(AnalysisDto.FromEntity).ToList();
    }
}
