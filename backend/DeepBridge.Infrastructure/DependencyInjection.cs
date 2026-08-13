using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Infrastructure.Auth;
using DeepBridge.Infrastructure.BackgroundJobs;
using DeepBridge.Infrastructure.ML;
using DeepBridge.Infrastructure.Persistence;
using DeepBridge.Infrastructure.Persistence.Repositories;
using DeepBridge.Infrastructure.Seed;
using DeepBridge.Infrastructure.Storage;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(this IServiceCollection services, IConfiguration config)
    {
        services.AddDbContext<AppDbContext>(options =>
            options.UseNpgsql(config.GetConnectionString("Postgres")));

        // Repositories — concrete registered once, exposed via specific interfaces (ISP)
        services.AddScoped<PatientRepository>();
        services.AddScoped<IPatientQueryRepository>(sp => sp.GetRequiredService<PatientRepository>());
        services.AddScoped<IPatientCommandRepository>(sp => sp.GetRequiredService<PatientRepository>());

        services.AddScoped<AnalysisRepository>();
        services.AddScoped<IAnalysisQueryRepository>(sp => sp.GetRequiredService<AnalysisRepository>());
        services.AddScoped<IAnalysisCommandRepository>(sp => sp.GetRequiredService<AnalysisRepository>());

        services.AddScoped<UserRepository>();
        services.AddScoped<IUserQueryRepository>(sp => sp.GetRequiredService<UserRepository>());
        services.AddScoped<IUserCommandRepository>(sp => sp.GetRequiredService<UserRepository>());

        // Services
        services.AddScoped<IJwtTokenService, JwtTokenService>();
        services.AddScoped<IFileStorageService, LocalFileStorageService>();
        services.AddSingleton<IPasswordHasher, BcryptPasswordHasher>();

        // Analysis engine — swap MockAnalysisEngine for real ML adapter when ready
        services.AddScoped<IAnalysisEngine, MockAnalysisEngine>();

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

        var excelPath = scope.ServiceProvider
            .GetRequiredService<IConfiguration>()["Dataset:ExcelPath"] ?? string.Empty;

        var seeder = new ExcelDataSeeder(db,
            scope.ServiceProvider.GetRequiredService<ILogger<ExcelDataSeeder>>());
        await seeder.SeedFromExcelAsync(excelPath);
    }
}
