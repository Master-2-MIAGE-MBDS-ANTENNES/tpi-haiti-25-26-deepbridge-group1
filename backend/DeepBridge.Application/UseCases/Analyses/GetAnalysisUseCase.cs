using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Analyses;

public class GetAnalysisUseCase(
    IAnalysisQueryRepository repo,
    IPatientQueryRepository patientQuery,
    ICurrentUserService currentUser)
{
    public async Task<AnalysisDto?> ExecuteAsync(Guid id, CancellationToken ct = default)
    {
        var analysis = await repo.GetByIdAsync(id, ct);
        if (analysis is null) return null;

        if (!currentUser.IsAdmin)
        {
            var patient = await patientQuery.GetByIdAsync(analysis.PatientId, ct);
            if (patient?.CreatedBy != currentUser.UserId) return null;
        }

        return AnalysisDto.FromEntity(analysis);
    }
}
