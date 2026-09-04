using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using MailKit.Net.Smtp;
using MailKit.Security;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using MimeKit;

namespace DeepBridge.Infrastructure.Email;

public class SmtpEmailService(IOptions<EmailOptions> options, ILogger<SmtpEmailService> logger) : IEmailService
{
    private const int MaxAttempts = 3;

    public async Task SendAnalysisResultAsync(Analysis analysis, Patient patient, CancellationToken ct = default)
    {
        if (string.IsNullOrWhiteSpace(patient.Email))
        {
            logger.LogDebug("Analyse {Id}: patient sans email, envoi ignoré.", analysis.Id);
            return;
        }

        var cfg     = options.Value;
        var message = BuildMessage(analysis, patient, cfg.From);

        for (var attempt = 1; attempt <= MaxAttempts; attempt++)
        {
            try
            {
                using var client = new SmtpClient();
                await client.ConnectAsync(cfg.Host, cfg.Port, SecureSocketOptions.StartTlsWhenAvailable, ct);

                if (!string.IsNullOrWhiteSpace(cfg.Username) && !string.IsNullOrWhiteSpace(cfg.Password))
                    await client.AuthenticateAsync(cfg.Username, cfg.Password, ct);

                await client.SendAsync(message, ct);
                await client.DisconnectAsync(true, ct);

                logger.LogInformation("Email résultats analyse {Id} envoyé à {Email}.", analysis.Id, patient.Email);
                return;
            }
            catch (OperationCanceledException) { throw; }
            catch (Exception ex) when (attempt < MaxAttempts)
            {
                var delay = TimeSpan.FromSeconds(attempt * 2);
                logger.LogWarning(ex,
                    "Envoi email analyse {Id} — tentative {Attempt}/{Max} échouée, retry dans {Delay}s.",
                    analysis.Id, attempt, MaxAttempts, delay.TotalSeconds);
                await Task.Delay(delay, ct);
            }
        }
    }

    private static MimeMessage BuildMessage(Analysis analysis, Patient patient, string from)
    {
        var msg = new MimeMessage();
        msg.From.Add(MailboxAddress.Parse(from));
        msg.To.Add(new MailboxAddress($"{patient.FirstName} {patient.LastName}", patient.Email!));
        msg.Subject = "Vos résultats d'analyse carotidienne — DeepBridge";

        var right  = analysis.RightCarotid;
        var left   = analysis.LeftCarotid;
        var status = analysis.Status.ToString().ToLowerInvariant();

        var body = new BodyBuilder
        {
            HtmlBody = $"""
                <h2>Résultats de votre analyse carotidienne</h2>
                <p>Bonjour {patient.FirstName} {patient.LastName},</p>
                <p>Votre analyse est <strong>{status}</strong>.</p>

                <table border="1" cellpadding="6" cellspacing="0">
                  <tr><th></th><th>Carotide droite</th><th>Carotide gauche</th></tr>
                  <tr>
                    <td>NASCET</td>
                    <td>{(right is null ? "—" : $"{right.NascetPercent}%")}</td>
                    <td>{(left  is null ? "—" : $"{left.NascetPercent}%")}</td>
                  </tr>
                  <tr>
                    <td>Sévérité</td>
                    <td>{right?.Severity ?? "—"}</td>
                    <td>{left?.Severity  ?? "—"}</td>
                  </tr>
                </table>

                <p><strong>Recommandation :</strong> {analysis.Recommendation ?? "—"}</p>
                <p>{analysis.RecommendationRationale}</p>

                <hr/>
                <p><em>Ce message est généré automatiquement par DeepBridge.
                Consultez votre médecin pour toute question.</em></p>
                """,
        };

        msg.Body = body.ToMessageBody();
        return msg;
    }
}
