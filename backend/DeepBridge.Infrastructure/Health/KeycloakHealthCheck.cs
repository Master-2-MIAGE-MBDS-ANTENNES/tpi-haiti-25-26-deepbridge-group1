using DeepBridge.Application.Ports;

namespace DeepBridge.Infrastructure.Health;

public class KeycloakHealthCheck(HttpClient client) : IKeycloakHealthCheck
{
    public async Task<bool> IsHealthyAsync(CancellationToken ct = default)
    {
        try
        {
            var response = await client.GetAsync(".well-known/openid-configuration", ct);
            return response.IsSuccessStatusCode;
        }
        catch
        {
            return false;
        }
    }
}
