using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Infrastructure.Auth;
using DeepBridge.Infrastructure.BackgroundJobs;
using DeepBridge.Infrastructure.Persistence;
using DeepBridge.Infrastructure.Persistence.Repositories;
using DeepBridge.Infrastructure.Storage;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace DeepBridge.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(this IServiceCollection services, IConfiguration config)
    {
        services.AddDbContext<AppDbContext>(options =>
            options.UseNpgsql(config.GetConnectionString("Postgres")));

        services.AddScoped<IPatientRepository, PatientRepository>();
        services.AddScoped<IAnalysisRepository, AnalysisRepository>();
        services.AddScoped<IUserRepository, UserRepository>();
        services.AddScoped<IJwtTokenService, JwtTokenService>();
        services.AddScoped<IFileStorageService, LocalFileStorageService>();
        services.AddSingleton<IPasswordHasher, BcryptPasswordHasher>();
        services.AddSingleton<AnalysisProcessorService>();
        services.AddHostedService(sp => sp.GetRequiredService<AnalysisProcessorService>());

        return services;
    }

    public static async Task SeedAsync(IServiceProvider services)
    {
        using var scope = services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
        var hasher = scope.ServiceProvider.GetRequiredService<IPasswordHasher>();

        await db.Database.MigrateAsync();

        if (!await db.Users.AnyAsync())
        {
            db.Users.Add(User.Create("admin@deepbridge.ht", hasher.Hash("Admin@1234"), "Admin", "DeepBridge", UserRole.Admin));
            db.Users.Add(User.Create("doctor@deepbridge.ht", hasher.Hash("Doctor@1234"), "Jean", "Médecin", UserRole.Doctor));
            await db.SaveChangesAsync();
        }
    }
}
