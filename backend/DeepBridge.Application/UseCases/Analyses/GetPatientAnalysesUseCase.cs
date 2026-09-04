using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class GetPatientAnalysesUseCase(
    IAnalysisQueryRepository repo,
    IPatientQueryRepository patientQuery,
    ICurrentUserService currentUser)
{
    public async Task<(IReadOnlyList<AnalysisDto>? Result, string? Error)> ExecuteAsync(
        Guid patientId, AnalysisStatus? status = null, CancellationToken ct = default)
    {
        var patient = await patientQuery.GetByIdAsync(patientId, ct);
        if (patient is null)
            return (null, "Patient introuvable.");

        if (!currentUser.IsAdmin && patient.CreatedBy != currentUser.UserId)
            return (null, "Patient introuvable.");

        var analyses = await repo.GetByPatientIdAsync(patientId, status, ct);
        return (analyses.Select(AnalysisDto.FromEntity).ToList(), null);
    }
}
