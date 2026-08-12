using DeepBridge.Application.DTOs;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace DeepBridge.Api.Middleware;

public class ResponseWrapperMiddleware(RequestDelegate next)
{
    private static readonly JsonSerializerOptions _json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull
    };

    private static readonly Dictionary<int, string> _messages = new()
    {
        [400] = "Requête invalide",
        [401] = "Authentification requise — fournir un token JWT valide",
        [403] = "Accès interdit — droits insuffisants",
        [404] = "Ressource non trouvée",
        [405] = "Méthode HTTP non autorisée",
        [409] = "Conflit — la ressource existe déjà",
        [415] = "Type de contenu non supporté",
        [429] = "Trop de requêtes",
        [500] = "Erreur interne du serveur"
    };

    public async Task InvokeAsync(HttpContext ctx)
    {
        var originalBody = ctx.Response.Body;
        using var buffer = new MemoryStream();
        ctx.Response.Body = buffer;

        await next(ctx);

        buffer.Seek(0, SeekOrigin.Begin);
        var bodyText = await new StreamReader(buffer).ReadToEndAsync();

        ctx.Response.Body = originalBody;

        var status = ctx.Response.StatusCode;

        if (status >= 400 && string.IsNullOrWhiteSpace(bodyText))
        {
            var message = _messages.GetValueOrDefault(status, "Une erreur s'est produite");
            var response = new ApiResponse<object>
            {
                Success = false,
                Status = status,
                Message = message
            };

            ctx.Response.ContentType = "application/json; charset=utf-8";
            await ctx.Response.WriteAsync(JsonSerializer.Serialize(response, _json));
            return;
        }

        if (!string.IsNullOrWhiteSpace(bodyText))
            await ctx.Response.WriteAsync(bodyText);
    }
}
