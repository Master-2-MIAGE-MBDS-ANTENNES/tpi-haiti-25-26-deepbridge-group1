using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Api.Endpoints;

public static class HealthEndpoints
{
    public static void MapHealthEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapGet("/health", async (IDbHealthCheck health, CancellationToken ct) =>
        {
            var ok = await health.IsHealthyAsync(ct);
            var response = ApiResponse<object>.Ok(
                new { database = ok ? "connected" : "unreachable" },
                ok ? "Service opérationnel" : "Service dégradé");
            return Results.Ok(response);
        })
        .WithName("Health")
        .WithTags("Health")
        .AllowAnonymous();
    }
}
