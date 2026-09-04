using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Api.Endpoints;

public static class HealthEndpoints
{
    public static void MapHealthEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapGet("/health", async (
            IDbHealthCheck db,
            IKeycloakHealthCheck keycloak,
            IMlWorkerHealthCheck mlWorker,
            CancellationToken ct) =>
        {
            var results = await Task.WhenAll(
                db.IsHealthyAsync(ct),
                keycloak.IsHealthyAsync(ct),
                mlWorker.IsHealthyAsync(ct));

            var allOk = results.All(r => r);
            var response = ApiResponse<object>.Ok(
                new
                {
                    database  = results[0] ? "connected" : "unreachable",
                    keycloak  = results[1] ? "connected" : "unreachable",
                    ml_worker = results[2] ? "connected" : "unreachable",
                },
                allOk ? "Service opérationnel" : "Service dégradé");
            return Results.Ok(response);
        })
        .WithName("Health")
        .WithTags("Health")
        .AllowAnonymous();
    }
}
