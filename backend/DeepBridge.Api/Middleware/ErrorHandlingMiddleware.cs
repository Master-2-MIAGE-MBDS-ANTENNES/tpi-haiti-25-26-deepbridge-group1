using DeepBridge.Application.DTOs;
using FluentValidation;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace DeepBridge.Api.Middleware;

public class ErrorHandlingMiddleware(RequestDelegate next, ILogger<ErrorHandlingMiddleware> logger)
{
    private static readonly JsonSerializerOptions _json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull
    };

    public async Task InvokeAsync(HttpContext ctx)
    {
        try
        {
            await next(ctx);
        }
        catch (ValidationException ex)
        {
            ctx.Response.StatusCode = 422;
            ctx.Response.ContentType = "application/json";
            var errors = ex.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage));
            var response = ApiResponse<object>.ValidationError(errors);
            await ctx.Response.WriteAsync(JsonSerializer.Serialize(response, _json));
        }
        catch (Exception ex)
        {
            logger.LogError(ex, "Unhandled exception");
            ctx.Response.StatusCode = 500;
            ctx.Response.ContentType = "application/json";
            var response = ApiResponse<object>.ServerError();
            await ctx.Response.WriteAsync(JsonSerializer.Serialize(response, _json));
        }
    }
}
