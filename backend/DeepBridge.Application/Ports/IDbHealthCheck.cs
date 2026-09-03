namespace DeepBridge.Application.Ports;

public interface IDbHealthCheck
{
    Task<bool> IsHealthyAsync(CancellationToken ct = default);
}
