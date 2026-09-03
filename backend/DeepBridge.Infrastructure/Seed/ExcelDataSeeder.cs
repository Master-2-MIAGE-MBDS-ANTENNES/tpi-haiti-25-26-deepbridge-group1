using ClosedXML.Excel;
using DeepBridge.Domain.Entities;
using DeepBridge.Infrastructure.Persistence;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.Seed;

public class ExcelDataSeeder(AppDbContext db, ILogger<ExcelDataSeeder> logger)
{
    public async Task SeedFromExcelAsync(string filePath, CancellationToken ct = default)
    {
        if (!File.Exists(filePath))
        {
            logger.LogWarning("Excel dataset not found at {Path} — skipping seed", filePath);
            return;
        }

        if (await db.Patients.AnyAsync(p => p.MedicalRecordNumber.StartsWith("CHU-"), ct))
        {
            logger.LogInformation("CHU dataset already seeded — skipping");
            return;
        }

        logger.LogInformation("Seeding database from Excel: {Path}", filePath);

        using var stream = new FileStream(filePath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        using var wb = new XLWorkbook(stream);
        var ws = wb.Worksheet(1);
        var rows = ws.RangeUsed()?.RowsUsed().Skip(1).ToList() ?? [];

        var patients = new List<Patient>();
        var analyses = new List<Analysis>();
        var seenMrns = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var row in rows)
        {
            try
            {
                var numero = row.Cell(2).GetString().Trim();
                if (string.IsNullOrWhiteSpace(numero)) continue;

                var mrn = $"CHU-{numero.PadLeft(4, '0')}";
                if (!seenMrns.Add(mrn)) continue;
                var dob = ParseDate(row.Cell(3));
                var sex = ParseSex(row.Cell(7).GetString());
                var symptomatic = ParseBool(row.Cell(8));

                var patient = Patient.Create(
                    firstName: "Patient",
                    lastName: numero,
                    medicalRecordNumber: mrn,
                    dateOfBirth: dob,
                    sex: sex,
                    symptomatic: symptomatic ?? false,
                    riskFactors: [],
                    notes: string.Empty);

                var interventionDate = ParseDateOnly(row.Cell(4));
                var rawTechnique      = ParseInt(row.Cell(9));
                var surgicalTechnique = rawTechnique.HasValue && Enum.IsDefined(typeof(Domain.Enums.SurgicalTechnique), rawTechnique.Value)
                    ? (Domain.Enums.SurgicalTechnique?)rawTechnique.Value
                    : null;
                var shunt = ParseBool(row.Cell(10));
                var arterio = ParseBool(row.Cell(11));
                var reInter = ParseBool(row.Cell(12));
                var anomaly = ParseBool(row.Cell(13));
                var anomalyNote = row.Cell(14).GetString().Trim().NullIfEmpty();
                var cplctionN = ParseBool(row.Cell(15));
                var aitAvc = ParseBool(row.Cell(16));
                var cplctionC = ParseBool(row.Cell(17));
                var cplctionJ30 = ParseBool(row.Cell(18));
                var startTime = ParseTime(row.Cell(19));
                var endTime = ParseTime(row.Cell(20));
                var clampDuration = ParseInt(row.Cell(21));
                var comments = row.Cell(22).GetString().Trim().NullIfEmpty();
                var hematoma = ParseBool(row.Cell(23));
                var codes = row.Cell(24).GetString().Trim().NullIfEmpty();

                var analysis = Analysis.Create(patient.Id, string.Empty);
                analysis.SetSurgicalData(
                    interventionDate,
                    surgicalTechnique,
                    shunt,
                    arterio,
                    reInter,
                    anomaly,
                    anomalyNote,
                    cplctionN,
                    aitAvc,
                    cplctionC,
                    cplctionJ30,
                    startTime,
                    endTime,
                    clampDuration,
                    hematoma,
                    codes,
                    comments);

                patients.Add(patient);
                analyses.Add(analysis);
            }
            catch (Exception ex)
            {
                logger.LogWarning(ex, "Skipping row {Row} — parse error", row.RowNumber());
            }
        }

        await db.Patients.AddRangeAsync(patients, ct);
        await db.Analyses.AddRangeAsync(analyses, ct);
        await db.SaveChangesAsync(ct);

        logger.LogInformation("Seeded {P} patients and {A} analyses from Excel", patients.Count, analyses.Count);
    }

    private static DateOnly? ParseDateOnly(IXLCell cell)
    {
        if (cell.TryGetValue<DateTime>(out var dt)) return DateOnly.FromDateTime(dt);
        if (DateTime.TryParse(cell.GetString(), out var dp)) return DateOnly.FromDateTime(dp);
        return null;
    }

    private static DateOnly? ParseDate(IXLCell cell)
    {
        if (cell.TryGetValue<DateTime>(out var dt)) return DateOnly.FromDateTime(dt);
        if (DateTime.TryParse(cell.GetString(), out var dp)) return DateOnly.FromDateTime(dp);
        return null;
    }

    private static TimeOnly? ParseTime(IXLCell cell)
    {
        if (cell.TryGetValue<DateTime>(out var dt)) return TimeOnly.FromDateTime(dt);
        var s = cell.GetString().Trim();
        if (TimeOnly.TryParse(s, out var t)) return t;
        return null;
    }

    private static bool? ParseBool(IXLCell cell)
    {
        if (cell.TryGetValue<bool>(out var b)) return b;
        var s = cell.GetString().Trim().ToLowerInvariant();
        if (s is "1" or "oui" or "yes" or "x" or "true") return true;
        if (s is "0" or "non" or "no" or "false") return false;
        if (cell.TryGetValue<double>(out var d)) return d != 0;
        return null;
    }

    private static int? ParseInt(IXLCell cell)
    {
        if (cell.TryGetValue<int>(out var i)) return i;
        if (cell.TryGetValue<double>(out var d)) return (int)d;
        if (int.TryParse(cell.GetString().Trim(), out var ip)) return ip;
        return null;
    }

    private static string ParseSex(string raw)
    {
        // La colonne « femme/homme » du dataset CHU est NUMÉRIQUE : 0 = femme, 1 = homme.
        // Sens retenu d'après l'ordre de l'intitulé et le ratio observé (71 % de 1), qui
        // correspond à la prédominance masculine de la chirurgie carotidienne.
        // Sans ce cas, toute valeur non « F » retombait sur "M" et les 365 patients
        // étaient enregistrés comme masculins.
        var s = raw.Trim().ToUpperInvariant();
        if (s is "0" or "F" or "FEMME" or "W" or "WOMAN") return "F";
        if (s is "1" or "H" or "HOMME" or "M" or "MAN") return "M";
        return "M";
    }
}

file static class StringExtensions
{
    public static string? NullIfEmpty(this string s) =>
        string.IsNullOrWhiteSpace(s) ? null : s;
}
