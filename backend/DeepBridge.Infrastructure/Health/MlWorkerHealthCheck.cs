using DeepBridge.Application.Ports;

namespace DeepBridge.Infrastructure.Health;

public class MlWorkerHealthCheck(HttpClient client) : IMlWorkerHealthCheck
{
    public async Task<bool> IsHealthyAsync(CancellationToken ct = default)
    {
        try
        {
            var response = await client.GetAsync("health", ct);
            return response.IsSuccessStatusCode;
        }
        catch
        {
            return false;
        }
    }
}
