namespace DeepBridge.Application.Ports;

public interface IMlWorkerHealthCheck
{
    Task<bool> IsHealthyAsync(CancellationToken ct = default);
}
