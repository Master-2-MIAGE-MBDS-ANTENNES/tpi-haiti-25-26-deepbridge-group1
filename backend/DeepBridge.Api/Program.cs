using DeepBridge.Api.Endpoints;
using DeepBridge.Api.Middleware;
using DeepBridge.Api.Services;
using DeepBridge.Application.Ports;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Application.UseCases.Dashboard;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Application.Validators;
using DeepBridge.Infrastructure;
using FluentValidation;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.IdentityModel.Tokens;
using NSwag;
using NSwag.Generation.Processors.Security;
using Serilog;
using System.Security.Claims;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading.RateLimiting;

// Load .env file for local development (gitignored)
var envFile = Path.Combine(Directory.GetCurrentDirectory(), "..", ".env");
if (File.Exists(envFile))
{
    foreach (var line in File.ReadAllLines(envFile))
    {
        if (string.IsNullOrWhiteSpace(line) || line.StartsWith('#')) continue;
        var parts = line.Split('=', 2);
        if (parts.Length == 2)
            Environment.SetEnvironmentVariable(parts[0].Trim(), parts[1].Trim());
    }
}

var builder = WebApplication.CreateBuilder(args);

// Serilog
builder.Host.UseSerilog((ctx, cfg) => cfg
    .ReadFrom.Configuration(ctx.Configuration)
    .WriteTo.Console()
    .WriteTo.File("logs/deepbridge-.log", rollingInterval: RollingInterval.Day));

// JSON snake_case
builder.Services.ConfigureHttpJsonOptions(opts =>
{
    opts.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower;
    opts.SerializerOptions.DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull;
});

// CORS
var allowedOrigins = builder.Configuration.GetSection("Cors:AllowedOrigins").Get<string[]>() ?? ["http://localhost:3000"];
builder.Services.AddCors(opts =>
    opts.AddDefaultPolicy(policy => policy
        .WithOrigins(allowedOrigins)
        .AllowAnyHeader()
        .AllowAnyMethod()
        .AllowCredentials()));

// JWT — Keycloak JWKS validation
var kcAuthority = builder.Configuration["Keycloak:Authority"]!;
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(opts =>
    {
        opts.Authority = kcAuthority;
        opts.RequireHttpsMetadata = builder.Configuration.GetValue<bool>("Keycloak:RequireHttpsMetadata");
        opts.TokenValidationParameters = new TokenValidationParameters
        {
            ValidateIssuer = false,   // issuer varies between internal/external Keycloak URL in dev
            ValidateAudience = false,
            ValidateLifetime = true,
        };
        opts.Events = new JwtBearerEvents
        {
            OnTokenValidated = ctx =>
            {
                // Map Keycloak realm_access.roles → standard ClaimTypes.Role
                var identity = ctx.Principal?.Identity as ClaimsIdentity;
                var realmAccessClaim = ctx.Principal?.FindFirst("realm_access")?.Value;
                if (identity is not null && realmAccessClaim is not null)
                {
                    var roles = JsonSerializer.Deserialize<JsonElement>(realmAccessClaim);
                    if (roles.TryGetProperty("roles", out var roleArray))
                    {
                        foreach (var role in roleArray.EnumerateArray())
                        {
                            var r = role.GetString();
                            if (r is not null)
                                identity.AddClaim(new Claim(ClaimTypes.Role, r));
                        }
                    }
                }
                return Task.CompletedTask;
            }
        };
    });
builder.Services.AddAuthorization(opts =>
{
    opts.AddPolicy("AdminOnly", p => p.RequireRole("admin"));
});

// Rate limiting
builder.Services.AddRateLimiter(opts =>
{
    opts.RejectionStatusCode = StatusCodes.Status429TooManyRequests;

    // Global : 100 req/min par IP
    opts.GlobalLimiter = PartitionedRateLimiter.Create<HttpContext, string>(ctx =>
    {
        // Les coupes DICOM sortent du plafond GLOBAL — il s'applique à toute requête, y
        // compris celles qui portent déjà une politique de route, donc une politique
        // dédiée seule n'y changerait rien. Elles gardent le leur, posé sur la route.
        //
        // Afficher une segmentation impose de lire CHAQUE coupe qu'elle référence : 623
        // sur la série TSA de 1230. À 100 requêtes par minute et sans file d'attente, la
        // quasi-totalité repartait en 429 — 867 rejets mesurés pour un seul chargement.
        // Le viewer n'en voyait rien, les échecs étant avalés coupe par coupe, et
        // l'adaptateur mourait plus loin sur une métadonnée absente : « Cannot read
        // properties of undefined (reading 'rows') », qui ne désigne pas la cause.
        //
        // La route reste AUTHENTIFIÉE et plafonnée. C'est le plafond qui était calibré
        // pour des appels d'API ordinaires, pas la protection qu'on retire.
        if (ctx.Request.Path.StartsWithSegments("/dataset/files"))
            return RateLimitPartition.GetNoLimiter<string>("dicom-slices");

        return RateLimitPartition.GetFixedWindowLimiter(
            partitionKey: ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
            factory: _ => new FixedWindowRateLimiterOptions
            {
                PermitLimit          = 100,
                Window               = TimeSpan.FromMinutes(1),
                QueueProcessingOrder = QueueProcessingOrder.OldestFirst,
                QueueLimit           = 0,
            });
    });

    // Les coupes DICOM : large, parce qu'un seul geste du médecin en demande des
    // centaines — mais borné, pour qu'un client emballé reste rattrapable.
    opts.AddPolicy("dicom-slices", ctx =>
        RateLimitPartition.GetFixedWindowLimiter(
            partitionKey: ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
            factory: _ => new FixedWindowRateLimiterOptions
            {
                PermitLimit          = 3000,
                Window               = TimeSpan.FromMinutes(1),
                QueueProcessingOrder = QueueProcessingOrder.OldestFirst,
                QueueLimit           = 0,
            }));

    // Stricter sur les créations d'analyses : 10/min par IP
    opts.AddPolicy("analysis", ctx =>
        RateLimitPartition.GetFixedWindowLimiter(
            partitionKey: ctx.Connection.RemoteIpAddress?.ToString() ?? "unknown",
            factory: _ => new FixedWindowRateLimiterOptions
            {
                PermitLimit          = 10,
                Window               = TimeSpan.FromMinutes(1),
                QueueProcessingOrder = QueueProcessingOrder.OldestFirst,
                QueueLimit           = 0,
            }));
});

// NSwag / OpenAPI avec JWT Bearer (Keycloak)
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddOpenApiDocument(doc =>
{
    doc.Title = "DeepBridge API";
    doc.Version = "v1";
    doc.Description = "API backend pour l'analyse de sténose carotidienne";

    doc.AddSecurity("Bearer", [], new NSwag.OpenApiSecurityScheme
    {
        Type = OpenApiSecuritySchemeType.Http,
        Scheme = "bearer",
        BearerFormat = "JWT",
        Description = "Token JWT obtenu depuis Keycloak (realm deepbridge)"
    });

    doc.OperationProcessors.Add(new AspNetCoreOperationSecurityScopeProcessor("Bearer"));
});

// Infrastructure (EF Core, Repositories, etc.)
builder.Services.AddInfrastructure(builder.Configuration);

// Application Use Cases
builder.Services.AddScoped<GetPatientsUseCase>();
builder.Services.AddScoped<GetPatientUseCase>();
builder.Services.AddScoped<CreatePatientUseCase>();
builder.Services.AddScoped<UpdatePatientUseCase>();
builder.Services.AddScoped<DeletePatientUseCase>();
builder.Services.AddScoped<GetPatientAnalysesUseCase>();
builder.Services.AddScoped<CreateAnalysisUseCase>();
builder.Services.AddScoped<GetAnalysisUseCase>();
builder.Services.AddScoped<RetryAnalysisUseCase>();
builder.Services.AddScoped<DeleteAnalysisUseCase>();
builder.Services.AddScoped<ListMaskRevisionsUseCase>();
builder.Services.AddScoped<UpdateAnalysisSurgicalDataUseCase>();
builder.Services.AddScoped<PatchAnalysisUseCase>();
builder.Services.AddScoped<CompareAnalysesUseCase>();
builder.Services.AddScoped<ExportAnalysesUseCase>();
builder.Services.AddScoped<GetDashboardSummaryUseCase>();
builder.Services.AddScoped<GetDashboardTrendsUseCase>();
builder.Services.AddScoped<GetDashboardStenosisDistributionUseCase>();
builder.Services.AddScoped<GetRecentAnalysesUseCase>();

// Validators
builder.Services.AddValidatorsFromAssemblyContaining<CreatePatientValidator>();

builder.Services.AddHttpContextAccessor();
builder.Services.AddScoped<ICurrentUserService, HttpCurrentUserService>();

var app = builder.Build();

// Middleware
app.UseMiddleware<CorrelationIdMiddleware>();
app.UseMiddleware<ErrorHandlingMiddleware>();
app.UseMiddleware<ResponseWrapperMiddleware>();
app.UseSerilogRequestLogging();
app.UseCors();
app.UseRateLimiter();
app.UseAuthentication();
app.UseAuthorization();

// Swagger UI via NSwag
app.UseOpenApi();
app.UseSwaggerUi(opts =>
{
    opts.DocumentTitle = "DeepBridge API";
    opts.Path = "/swagger";
});

// Endpoints
app.MapHealthEndpoints();
app.MapPatientEndpoints();
app.MapAnalysisEndpoints();
app.MapAnalysisOutputEndpoints();
app.MapDatasetEndpoints();
app.MapExportEndpoints();
app.MapDashboardEndpoints();

// DB Migration + Seed
await DependencyInjection.SeedAsync(app.Services);

// Recovery : re-enqueue les analyses pending/running interrompues au dernier arrêt
await DependencyInjection.RecoverPendingAnalysesAsync(app.Services);

app.Run();

// Expose Program for WebApplicationFactory in integration tests
public partial class Program { }
