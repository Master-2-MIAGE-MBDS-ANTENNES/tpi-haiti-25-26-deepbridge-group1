using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using DeepBridge.Infrastructure.Dataset;
using DeepBridge.Infrastructure.Metrics;
using DeepBridge.Domain.Enums;
using DeepBridge.Infrastructure.BackgroundJobs;
using DeepBridge.Infrastructure.Email;
using DeepBridge.Infrastructure.Health;
using DeepBridge.Infrastructure.ML;
using DeepBridge.Infrastructure.Persistence;
using DeepBridge.Infrastructure.Persistence.Repositories;
using DeepBridge.Infrastructure.Seed;
using DeepBridge.Infrastructure.Storage;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Http.Resilience;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(this IServiceCollection services, IConfiguration config)
    {
        services.AddOptions<StorageOptions>()
                .BindConfiguration(StorageOptions.SectionName)
                .ValidateDataAnnotations()
                .ValidateOnStart();

        services.AddOptions<DatasetOptions>()
                .BindConfiguration(DatasetOptions.SectionName)
                .ValidateDataAnnotations()
                .ValidateOnStart();

        services.AddOptions<EmailOptions>()
                .BindConfiguration(EmailOptions.SectionName)
                .ValidateDataAnnotations()
                .ValidateOnStart();

        services.AddDbContext<AppDbContext>(options =>
            options.UseNpgsql(config.GetConnectionString("Postgres"))
                   // Le snapshot de migration peut être en retard sur le modèle (ex. après
                   // un bump de EF Core) sans que le schéma DB soit désynchronisé.
                   // PendingModelChangesWarning est promue en erreur depuis EF Core 9 — on la
                   // rétrograde en avertissement le temps de générer la migration manquante.
                   .ConfigureWarnings(w => w.Ignore(RelationalEventId.PendingModelChangesWarning)));

        services.AddScoped<IDbHealthCheck, DbHealthCheck>();

        // Repositories — concrete registered once, exposed via specific interfaces (ISP)
        services.AddScoped<PatientRepository>();
        services.AddScoped<IPatientQueryRepository>(sp => sp.GetRequiredService<PatientRepository>());
        services.AddScoped<IPatientCommandRepository>(sp => sp.GetRequiredService<PatientRepository>());

        services.AddScoped<AnalysisRepository>();
        services.AddScoped<IAnalysisQueryRepository>(sp => sp.GetRequiredService<AnalysisRepository>());
        services.AddScoped<IAnalysisCommandRepository>(sp => sp.GetRequiredService<AnalysisRepository>());

        services.AddScoped<MaskRevisionRepository>();
        services.AddScoped<IMaskRevisionQueryRepository>(sp => sp.GetRequiredService<MaskRevisionRepository>());
        services.AddScoped<IMaskRevisionCommandRepository>(sp => sp.GetRequiredService<MaskRevisionRepository>());

        services.AddScoped<IDashboardRepository, DashboardRepository>();

        // Services
        services.AddScoped<IFileStorageService, LocalFileStorageService>();
        services.AddScoped<IAnalysisOutputRepository, LocalAnalysisOutputRepository>();

        services.AddHttpClient<MlWorkerAnalysisEngine>(client =>
        {
            var baseUrl = config["MlWorker:BaseUrl"]
                ?? throw new InvalidOperationException("MlWorker:BaseUrl manquant dans la configuration.");
            client.BaseAddress = new Uri(baseUrl);
            client.Timeout = TimeSpan.FromMinutes(10);
        })
        // POST /analyze n'est PAS idempotent — retry désactivé. Le circuit breaker seul :
        // dès que le worker est identifié down, les appels suivants échouent en quelques ms
        // au lieu d'attendre 10 min avant de timeout.
        // MaxRetryAttempts=1 minimum requis par AddStandardResilienceHandler ; le retry ne
        // se déclenchera jamais en pratique car ShouldHandle exclut les HttpRequestException
        // normales (timeout, connexion refusée). SamplingDuration >= 2x AttemptTimeout.
        .AddStandardResilienceHandler(opts =>
        {
            opts.TotalRequestTimeout.Timeout      = TimeSpan.FromMinutes(11);
            opts.AttemptTimeout.Timeout           = TimeSpan.FromMinutes(10);
            opts.Retry.MaxRetryAttempts           = 1;
            opts.Retry.Delay                      = TimeSpan.Zero;
            opts.CircuitBreaker.SamplingDuration  = TimeSpan.FromMinutes(21); // >= 2x AttemptTimeout
            opts.CircuitBreaker.FailureRatio      = 0.5;
            opts.CircuitBreaker.MinimumThroughput = 3;
            opts.CircuitBreaker.BreakDuration     = TimeSpan.FromSeconds(60);
        });
        // Résolu DEPUIS le client typé, et non reconstruit : `AddScoped<IAnalysisEngine,
        // MlWorkerAnalysisEngine>` fabriquait une seconde instance avec un HttpClient tiré
        // du conteneur, donc sans le BaseAddress réglé ci-dessus. Chaque analyse échouait
        // sur « An invalid request URI was provided ». Même motif que les dépôts plus haut.
        services.AddScoped<IAnalysisEngine>(sp => sp.GetRequiredService<MlWorkerAnalysisEngine>());

        // Client SÉPARÉ de celui de l'analyse, et court : savoir si MedSAM2 est installé
        // est une question à laquelle l'écran attend une réponse tout de suite. Partager le
        // client de l'analyse lui imposerait son délai de dix minutes.
        // GET idempotent : retry + circuit breaker via le handler standard.
        services.AddHttpClient<MlWorkerSegmentationStatus>(client =>
        {
            var baseUrl = config["MlWorker:BaseUrl"]
                ?? throw new InvalidOperationException("MlWorker:BaseUrl manquant dans la configuration.");
            client.BaseAddress = new Uri(baseUrl);
            client.Timeout = TimeSpan.FromSeconds(5);
        })
        .AddStandardResilienceHandler(opts =>
        {
            opts.Retry.MaxRetryAttempts       = 2;
            opts.Retry.Delay                  = TimeSpan.FromMilliseconds(200);
            opts.CircuitBreaker.BreakDuration = TimeSpan.FromSeconds(15);
        });
        // Résolu DEPUIS le client typé, pour la même raison qu'au-dessus : le reconstruire
        // depuis le conteneur perdrait le BaseAddress.
        services.AddScoped<ISegmentationStatusProvider>(
            sp => sp.GetRequiredService<MlWorkerSegmentationStatus>());

        services.AddScoped<IDatasetCatalog, ManifestDatasetCatalog>();

        // Une révision se mesure sans inférence — quelques secondes — mais elle passe par
        // le chargement de la série et le recadrage. Deux minutes, donc : bien plus qu'un
        // simple statut, bien moins que les dix minutes d'une analyse complète.
        // POST avec payload médical — pas de retry. Circuit breaker pour fail-fast.
        services.AddHttpClient<MlWorkerMaskRevisionRelay>(client =>
        {
            var baseUrl = config["MlWorker:BaseUrl"]
                ?? throw new InvalidOperationException("MlWorker:BaseUrl manquant dans la configuration.");
            client.BaseAddress = new Uri(baseUrl);
            client.Timeout = TimeSpan.FromMinutes(2);
        })
        .AddStandardResilienceHandler(opts =>
        {
            opts.TotalRequestTimeout.Timeout      = TimeSpan.FromMinutes(3);
            opts.AttemptTimeout.Timeout           = TimeSpan.FromMinutes(2);
            opts.Retry.MaxRetryAttempts           = 1;
            opts.Retry.Delay                      = TimeSpan.Zero;
            opts.CircuitBreaker.SamplingDuration  = TimeSpan.FromMinutes(5); // >= 2x AttemptTimeout (4min)
            opts.CircuitBreaker.FailureRatio      = 0.5;
            opts.CircuitBreaker.MinimumThroughput = 2;
            opts.CircuitBreaker.BreakDuration     = TimeSpan.FromSeconds(60);
        });
        services.AddScoped<IMaskRevisionRelay>(
            sp => sp.GetRequiredService<MlWorkerMaskRevisionRelay>());

        // Prompt MedSAM2 : une coupe en ~2 s. Mais le MÊME client relaie la propagation,
        // qui en traite jusqu'à 33 : mesurée à 28,7 s sur une machine au repos, et jusqu'à
        // 3,9 s par coupe machine chargée — soit deux bonnes minutes dans le pire cas. Le
        // délai est celui du plus long des deux appels, sans quoi la propagation
        // s'interromprait côté API alors que le worker travaille encore.
        // POST avec état MedSAM2 — pas de retry. Circuit breaker pour fail-fast.
        services.AddHttpClient<MlWorkerSegmentationPrompter>(client =>
        {
            var baseUrl = config["MlWorker:BaseUrl"]
                ?? throw new InvalidOperationException("MlWorker:BaseUrl manquant dans la configuration.");
            client.BaseAddress = new Uri(baseUrl);
            client.Timeout = TimeSpan.FromMinutes(3);
        })
        .AddStandardResilienceHandler(opts =>
        {
            opts.TotalRequestTimeout.Timeout      = TimeSpan.FromMinutes(4);
            opts.AttemptTimeout.Timeout           = TimeSpan.FromMinutes(3);
            opts.Retry.MaxRetryAttempts           = 1;
            opts.Retry.Delay                      = TimeSpan.Zero;
            opts.CircuitBreaker.SamplingDuration  = TimeSpan.FromMinutes(7); // >= 2x AttemptTimeout (6min)
            opts.CircuitBreaker.FailureRatio      = 0.5;
            opts.CircuitBreaker.MinimumThroughput = 2;
            opts.CircuitBreaker.BreakDuration     = TimeSpan.FromSeconds(60);
        });
        services.AddScoped<ISegmentationPrompter>(
            sp => sp.GetRequiredService<MlWorkerSegmentationPrompter>());

        // Health checks — délai court : un check est attendu en temps réel
        services.AddHttpClient<KeycloakHealthCheck>(client =>
        {
            var authority = config["Keycloak:Authority"]
                ?? throw new InvalidOperationException("Keycloak:Authority manquant dans la configuration.");
            client.BaseAddress = new Uri(authority.TrimEnd('/') + "/");
            client.Timeout = TimeSpan.FromSeconds(3);
        });
        services.AddScoped<IKeycloakHealthCheck>(sp => sp.GetRequiredService<KeycloakHealthCheck>());

        services.AddHttpClient<MlWorkerHealthCheck>(client =>
        {
            var baseUrl = config["MlWorker:BaseUrl"]
                ?? throw new InvalidOperationException("MlWorker:BaseUrl manquant dans la configuration.");
            client.BaseAddress = new Uri(baseUrl);
            client.Timeout = TimeSpan.FromSeconds(3);
        });
        services.AddScoped<IMlWorkerHealthCheck>(sp => sp.GetRequiredService<MlWorkerHealthCheck>());

        // Email — NoOp si Email:Host absent (dev sans Mailpit)
        if (!string.IsNullOrWhiteSpace(config["Email:Host"]))
            services.AddScoped<IEmailService, SmtpEmailService>();
        else
            services.AddScoped<IEmailService, NoOpEmailService>();

        // File d'attente d'analyses — concret enregistré une fois, exposé via le port
        services.AddSingleton<IQueueMetrics, AnalysisQueueMetrics>();
        services.AddSingleton<AnalysisProcessorService>();
        services.AddSingleton<IAnalysisQueue>(sp => sp.GetRequiredService<AnalysisProcessorService>());
        services.AddHostedService(sp => sp.GetRequiredService<AnalysisProcessorService>());

        return services;
    }

    public static async Task SeedAsync(IServiceProvider services)
    {
        using var scope = services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

        await db.Database.MigrateAsync();

        var config    = scope.ServiceProvider.GetRequiredService<IConfiguration>();
        var excelPath = config["Dataset:ExcelPath"] ?? string.Empty;
        // À QUI appartient le corpus. Le seed tourne au démarrage, sans utilisateur
        // connecté : personne ne peut le déduire, il faut le déclarer. Sans ce `sub`, les
        // 365 dossiers naissent sans propriétaire et n'apparaissent chez aucun compte
        // non-admin (cf. `ExcelDataSeeder.SeedFromExcelAsync`).
        var owner     = config["Dataset:OwnerUserId"];

        var seeder = new ExcelDataSeeder(db,
            scope.ServiceProvider.GetRequiredService<ILogger<ExcelDataSeeder>>());
        await seeder.SeedFromExcelAsync(excelPath, owner);
    }

    public static async Task RecoverPendingAnalysesAsync(IServiceProvider services)
    {
        using var scope = services.CreateScope();
        var queryRepo = scope.ServiceProvider.GetRequiredService<IAnalysisQueryRepository>();
        var cmdRepo   = scope.ServiceProvider.GetRequiredService<IAnalysisCommandRepository>();
        var queue     = scope.ServiceProvider.GetRequiredService<IAnalysisQueue>();
        var logger    = scope.ServiceProvider.GetRequiredService<ILogger<AnalysisProcessorService>>();

        var incomplete = await queryRepo.GetIncompleteAsync();
        if (incomplete.Count == 0) return;

        logger.LogInformation("Recovery: {Count} analyse(s) incomplète(s) trouvée(s) au démarrage.", incomplete.Count);

        foreach (var analysis in incomplete)
        {
            if (analysis.Status == AnalysisStatus.Running)
            {
                analysis.MarkPending();
                await cmdRepo.UpdateAsync(analysis);
            }

            queue.TryEnqueue(analysis.Id);
        }

        logger.LogInformation("Recovery: {Count} analyse(s) re-enqueued.", incomplete.Count);
    }
}
