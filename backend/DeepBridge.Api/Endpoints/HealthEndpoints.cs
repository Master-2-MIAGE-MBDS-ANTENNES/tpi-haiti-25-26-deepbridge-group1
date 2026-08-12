using DeepBridge.Application.DTOs;
using DeepBridge.Infrastructure.Persistence;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Api.Endpoints;

public static class HealthEndpoints
{
    public static void MapHealthEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapGet("/health", async (AppDbContext db) =>
        {
            try
            {
                await db.Database.ExecuteSqlRawAsync("SELECT 1");
                var response = ApiResponse<object>.Ok(
                    new { database = "connected" },
                    "Service opérationnel");
                return Results.Ok(response);
            }
            catch
            {
                var response = ApiResponse<object>.Ok(
                    new { database = "unreachable" },
                    "Service dégradé");
                return Results.Ok(response);
            }
        })
        .WithName("Health")
        .WithTags("Health")
        .AllowAnonymous();
    }
}
