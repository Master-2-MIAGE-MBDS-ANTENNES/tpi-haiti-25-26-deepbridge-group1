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

    /// <summary>
    /// Habille d'une enveloppe JSON les réponses d'erreur SANS corps, et laisse passer tout
    /// le reste OCTET POUR OCTET.
    ///
    /// La version précédente tamponnait chaque réponse en mémoire puis la relisait comme du
    /// TEXTE (`StreamReader.ReadToEndAsync`) avant de la réécrire. Sur du binaire, les
    /// séquences invalides en UTF-8 étaient remplacées : le DICOM SEG d'une analyse arrivait
    /// tronqué de quelques centaines d'octets sur 28 Mo, et les masques comme les aperçus
    /// avec lui. Le `Content-Length` restait celui du fichier d'origine, si bien que la
    /// panne se lisait « connexion interrompue » côté client — jamais « fichier corrompu ».
    /// Aucun contrôle ne l'a vu : ils vérifiaient le code HTTP, pas les octets.
    ///
    /// On ne tamponne donc plus rien. Un flux d'observation compte ce qui est écrit, et
    /// l'enveloppe n'est posée que si RIEN ne l'a été — seul cas où les en-têtes sont encore
    /// modifiables. Au passage, une analyse ne fait plus transiter 28 Mo par la mémoire du
    /// serveur.
    /// </summary>
    public async Task InvokeAsync(HttpContext ctx)
    {
        var originalBody = ctx.Response.Body;
        var observed = new WriteObservingStream(originalBody);
        ctx.Response.Body = observed;

        try
        {
            await next(ctx);
        }
        finally
        {
            ctx.Response.Body = originalBody;
        }

        if (ctx.Response.StatusCode < 400 || observed.BytesWritten > 0)
            return;

        var status = ctx.Response.StatusCode;
        var response = new ApiResponse<object>
        {
            Success = false,
            Status = status,
            Message = _messages.GetValueOrDefault(status, "Une erreur s'est produite"),
        };
        ctx.Response.ContentType = "application/json; charset=utf-8";
        await ctx.Response.WriteAsync(JsonSerializer.Serialize(response, _json));
    }

    /// <summary>
    /// Laisse passer les octets sans les toucher, et retient seulement s'il y en a eu.
    ///
    /// C'est tout ce dont le middleware a besoin : savoir si une réponse d'erreur est vide.
    /// Lire le corps pour répondre à cette question coûtait son intégrité.
    /// </summary>
    private sealed class WriteObservingStream(Stream inner) : Stream
    {
        public long BytesWritten { get; private set; }

        public override bool CanRead => false;
        public override bool CanSeek => false;
        public override bool CanWrite => true;
        public override long Length => throw new NotSupportedException();
        public override long Position
        {
            get => throw new NotSupportedException();
            set => throw new NotSupportedException();
        }

        public override void Write(byte[] b, int offset, int count)
        {
            BytesWritten += count;
            inner.Write(b, offset, count);
        }

        public override void Write(ReadOnlySpan<byte> buffer)
        {
            BytesWritten += buffer.Length;
            inner.Write(buffer);
        }

        public override Task WriteAsync(byte[] b, int offset, int count, CancellationToken ct)
        {
            BytesWritten += count;
            return inner.WriteAsync(b, offset, count, ct);
        }

        public override ValueTask WriteAsync(ReadOnlyMemory<byte> buffer, CancellationToken ct = default)
        {
            BytesWritten += buffer.Length;
            return inner.WriteAsync(buffer, ct);
        }

        public override void Flush() => inner.Flush();
        public override Task FlushAsync(CancellationToken ct) => inner.FlushAsync(ct);
        public override int Read(byte[] b, int offset, int count) => throw new NotSupportedException();
        public override long Seek(long offset, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long value) => throw new NotSupportedException();
    }
}
