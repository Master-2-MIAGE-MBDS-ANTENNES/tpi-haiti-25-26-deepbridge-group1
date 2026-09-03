using DeepBridge.Application.Ports;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence;

public class DbHealthCheck(AppDbContext db) : IDbHealthCheck
{
    public async Task<bool> IsHealthyAsync(CancellationToken ct = default)
    {
        try
        {
            await db.Database.ExecuteSqlRawAsync("SELECT 1", ct);
            return true;
        }
        catch
        {
            return false;
        }
    }
}
