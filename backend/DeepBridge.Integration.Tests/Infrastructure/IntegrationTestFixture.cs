using DeepBridge.Infrastructure.Persistence;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using System.Security.Claims;
using System.Text.Encodings.Web;
using Testcontainers.PostgreSql;
using Xunit;

namespace DeepBridge.Integration.Tests.Infrastructure;

public sealed class IntegrationTestFixture : IAsyncLifetime
{
    private readonly PostgreSqlContainer _postgres = new PostgreSqlBuilder()
        .WithDatabase("deepbridge_test")
        .WithUsername("postgres")
        .WithPassword("postgres")
        .Build();

    public HttpClient Client { get; private set; } = null!;
    public HttpClient AdminClient { get; private set; } = null!;
    /// <summary>Client sans aucun schéma d'authentification automatique, pour tester les 401.</summary>
    public HttpClient AnonymousClient { get; private set; } = null!;

    public async Task InitializeAsync()
    {
        await _postgres.StartAsync();

        var tmpBase = Path.Combine(Path.GetTempPath(), "deepbridge_tests_" + Guid.NewGuid().ToString("N"));

        var factory = new WebApplicationFactory<Program>()
            .WithWebHostBuilder(builder =>
            {
                builder.ConfigureAppConfiguration((_, cfg) =>
                {
                    cfg.AddInMemoryCollection(new Dictionary<string, string?>
                    {
                        ["ConnectionStrings:Postgres"]  = _postgres.GetConnectionString(),
                        ["Keycloak:Authority"]           = "http://localhost:8080/realms/deepbridge",
                        ["Keycloak:RequireHttpsMetadata"] = "false",
                        ["MlWorker:BaseUrl"]             = "http://localhost:5001",
                        ["Storage:DicomBasePath"]        = Path.Combine(tmpBase, "dicom"),
                        ["Storage:OutputsBasePath"]      = Path.Combine(tmpBase, "outputs"),
                        ["Storage:BackupsBasePath"]      = Path.Combine(tmpBase, "backups"),
                        ["Dataset:Root"]                 = Path.Combine(tmpBase, "dataset"),
                        ["Email:Host"]                   = "localhost",   // NoOp email (Host vide échoue la validation, "localhost" passe)
                        ["Serilog:MinimumLevel:Default"] = "Warning",
                    });
                });

                builder.ConfigureTestServices(services =>
                {
                    // Remplace l'authentification JWT par un schéma de test
                    services.AddAuthentication(defaultScheme: "Test")
                        .AddScheme<AuthenticationSchemeOptions, TestAuthHandler>("Test", null)
                        .AddScheme<AuthenticationSchemeOptions, TestAdminAuthHandler>("TestAdmin", null);

                    // Remplace le DbContext pour ignorer PendingModelChangesWarning en tests
                    services.RemoveAll<DbContextOptions<AppDbContext>>();
                    services.RemoveAll<AppDbContext>();
                    services.AddDbContext<AppDbContext>((sp, opts) =>
                    {
                        var config = sp.GetRequiredService<IConfiguration>();
                        opts.UseNpgsql(config.GetConnectionString("Postgres"))
                            .ConfigureWarnings(w =>
                                w.Ignore(RelationalEventId.PendingModelChangesWarning));
                    });

                });
            });

        Client      = factory.CreateClient();
        // Ajouter le header X-Test-Auth pour être authentifié via TestAuthHandler
        Client.DefaultRequestHeaders.Add("X-Test-Auth", "true");

        AdminClient = factory.CreateClient();
        AdminClient.DefaultRequestHeaders.Add("X-Test-Auth", "true");
        AdminClient.DefaultRequestHeaders.Add("X-Test-Role", "admin");

        // Client anonyme : pas de header X-Test-Auth → TestAuthHandler retourne NoResult → 401
        AnonymousClient = factory.CreateClient();
    }

    public async Task DisposeAsync() => await _postgres.DisposeAsync();
}

/// <summary>
/// Authentifie si le header X-Test-Auth: true est présent (rôle depuis X-Test-Role, doctor par défaut).
/// Retourne NoResult sinon, ce qui permet de simuler une requête non authentifiée.
/// </summary>
public class TestAuthHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder)
    : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        // Sans le header X-Test-Auth, on n'est pas authentifié → 401 sur les routes protégées
        if (!Request.Headers.TryGetValue("X-Test-Auth", out _))
            return Task.FromResult(AuthenticateResult.NoResult());

        var role = Request.Headers.TryGetValue("X-Test-Role", out var r) ? r.ToString() : "doctor";
        var claims = new[]
        {
            new Claim("sub",                "test-user-id"),
            new Claim("preferred_username", "test.doctor"),
            new Claim(ClaimTypes.Role,      role),
        };
        var ticket = new AuthenticationTicket(
            new ClaimsPrincipal(new ClaimsIdentity(claims, "Test")), "Test");
        return Task.FromResult(AuthenticateResult.Success(ticket));
    }
}

/// <summary>Authentifie comme administrateur.</summary>
public class TestAdminAuthHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder)
    : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        var claims = new[]
        {
            new Claim("sub",                "test-admin-id"),
            new Claim("preferred_username", "test.admin"),
            new Claim(ClaimTypes.Role,      "admin"),
        };
        var ticket = new AuthenticationTicket(
            new ClaimsPrincipal(new ClaimsIdentity(claims, "Test")), "TestAdmin");
        return Task.FromResult(AuthenticateResult.Success(ticket));
    }
}
