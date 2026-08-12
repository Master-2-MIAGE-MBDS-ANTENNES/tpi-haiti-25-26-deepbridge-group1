using DeepBridge.Application.DTOs;
using DeepBridge.Application.UseCases.Auth;
using FluentValidation;

namespace DeepBridge.Api.Endpoints;

public static class AuthEndpoints
{
    public static void MapAuthEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapPost("/auth/login", async (LoginRequest req, LoginUseCase useCase, IValidator<LoginRequest> validator) =>
        {
            var validation = await validator.ValidateAsync(req);
            if (!validation.IsValid)
            {
                var errors = validation.Errors.Select(e => new ApiError(e.PropertyName, e.ErrorMessage));
                return Results.UnprocessableEntity(ApiResponse<object>.ValidationError(errors));
            }

            var result = await useCase.ExecuteAsync(req);
            if (result is null)
                return Results.Unauthorized();

            return Results.Ok(ApiResponse<LoginResponse>.Ok(result, "Connexion réussie"));
        })
        .WithName("Login")
        .WithTags("Auth")
        .AllowAnonymous();
    }
}
