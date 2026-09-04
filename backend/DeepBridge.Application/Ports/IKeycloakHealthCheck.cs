namespace DeepBridge.Application.Ports;

public interface IKeycloakHealthCheck
{
    Task<bool> IsHealthyAsync(CancellationToken ct = default);
}
