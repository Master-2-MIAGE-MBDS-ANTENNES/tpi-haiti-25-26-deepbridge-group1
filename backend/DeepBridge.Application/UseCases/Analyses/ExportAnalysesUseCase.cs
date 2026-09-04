using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Enums;

namespace DeepBridge.Application.UseCases.Analyses;

public class ExportAnalysesUseCase(IAnalysisQueryRepository query)
{
    private static readonly JsonSerializerOptions JsonOpts = new()
    {
        PropertyNamingPolicy        = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition      = JsonIgnoreCondition.WhenWritingNull,
        WriteIndented               = true,
    };

    public async Task<(byte[] Data, string ContentType, string FileName, string? Error)> ExecuteAsync(
        ExportAnalysesRequest req, CancellationToken ct = default)
    {
        Guid? patientId = null;
        if (req.PatientId is not null && !Guid.TryParse(req.PatientId, out var pid))
            return ([], "", "", "PatientId invalide.");
        else if (req.PatientId is not null) patientId = Guid.Parse(req.PatientId);

        AnalysisStatus? status = null;
        if (req.Status is not null && !Enum.TryParse<AnalysisStatus>(req.Status, true, out var s))
            return ([], "", "", $"Statut invalide : '{req.Status}'.");
        else if (req.Status is not null) status = Enum.Parse<AnalysisStatus>(req.Status, true);

        DateTime? from = req.From is not null ? DateTime.Parse(req.From, null, System.Globalization.DateTimeStyles.RoundtripKind) : null;
        DateTime? to   = req.To   is not null ? DateTime.Parse(req.To,   null, System.Globalization.DateTimeStyles.RoundtripKind) : null;

        var analyses = await query.GetByFiltersAsync(patientId, status, from, to, ct);
        var dtos = analyses.Select(AnalysisDto.FromEntity).ToList();

        var stamp = DateTime.UtcNow.ToString("yyyyMMdd_HHmmss");

        if (req.Format.Equals("json", StringComparison.OrdinalIgnoreCase))
        {
            var json = JsonSerializer.SerializeToUtf8Bytes(dtos, JsonOpts);
            return (json, "application/json", $"analyses_{stamp}.json", null);
        }

        // CSV
        var csv = new StringBuilder();
        csv.AppendLine(
            "id,patient_id,status,model_variant,created_at,completed_at," +
            "right_nascet_pct,right_severity,left_nascet_pct,left_severity," +
            "success_probability,complication_risk,recommendation");

        foreach (var a in dtos)
        {
            csv.AppendLine(string.Join(',',
                Escape(a.Id), Escape(a.PatientId), Escape(a.Status), Escape(a.ModelVariant),
                Escape(a.CreatedAt), Escape(a.CompletedAt),
                a.RightCarotid?.NascetPercent.ToString() ?? "",
                Escape(a.RightCarotid?.Severity),
                a.LeftCarotid?.NascetPercent.ToString() ?? "",
                Escape(a.LeftCarotid?.Severity),
                a.SuccessProbability?.ToString("F4") ?? "",
                a.ComplicationRisk?.ToString("F4") ?? "",
                Escape(a.Recommendation)));
        }

        var bytes = Encoding.UTF8.GetBytes(csv.ToString());
        return (bytes, "text/csv; charset=utf-8", $"analyses_{stamp}.csv", null);
    }

    private static string Escape(string? v)
    {
        if (v is null) return "";
        if (v.Contains(',') || v.Contains('"') || v.Contains('\n'))
            return $"\"{v.Replace("\"", "\"\"")}\"";
        return v;
    }
}
