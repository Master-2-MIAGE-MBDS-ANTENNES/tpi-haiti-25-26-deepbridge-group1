using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IEmailService
{
    Task SendAnalysisResultAsync(Analysis analysis, Patient patient, CancellationToken ct = default);
}
