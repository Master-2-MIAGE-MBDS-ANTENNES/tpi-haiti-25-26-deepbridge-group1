using DeepBridge.Api.Endpoints;
using DeepBridge.Api.Middleware;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.UseCases.Analyses;
using DeepBridge.Application.UseCases.Auth;
using DeepBridge.Application.UseCases.Patients;
using DeepBridge.Application.Validators;
using DeepBridge.Infrastructure;
using FluentValidation;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.IdentityModel.Tokens;
using NSwag;
using NSwag.Generation.Processors.Security;
using Serilog;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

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

// JWT Authentication
var jwtConfig = builder.Configuration.GetSection("Jwt");
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(opts =>
    {
        opts.TokenValidationParameters = new TokenValidationParameters
        {
            ValidateIssuer = true,
            ValidateAudience = true,
            ValidateLifetime = true,
            ValidateIssuerSigningKey = true,
            ValidIssuer = jwtConfig["Issuer"],
            ValidAudience = jwtConfig["Audience"],
            IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(jwtConfig["Secret"]!))
        };
    });
builder.Services.AddAuthorization();

// NSwag / OpenAPI avec JWT Bearer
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
        Description = "Entre ton JWT token (obtenu via POST /auth/login)"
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
builder.Services.AddScoped<LoginUseCase>();

// Validators
builder.Services.AddValidatorsFromAssemblyContaining<CreatePatientValidator>();

var app = builder.Build();

// Middleware
app.UseMiddleware<ErrorHandlingMiddleware>();
app.UseMiddleware<ResponseWrapperMiddleware>();
app.UseSerilogRequestLogging();
app.UseCors();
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
app.MapAuthEndpoints();
app.MapPatientEndpoints();
app.MapAnalysisEndpoints();

// DB Migration + Seed
await DependencyInjection.SeedAsync(app.Services);

app.Run();
