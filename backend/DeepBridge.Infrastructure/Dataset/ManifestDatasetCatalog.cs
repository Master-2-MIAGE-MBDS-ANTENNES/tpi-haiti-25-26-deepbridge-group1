using System.Globalization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Logging;

namespace DeepBridge.Infrastructure.Dataset;

/// <summary>
/// Catalogue lu dans <c>manifest.csv</c>, produit par l'outillage d'extraction.
///
/// Deux règles, reprises de <c>ml/tools/fixture_server.py</c> qui servait cette route
/// jusqu'ici :
///
/// <list type="bullet">
/// <item>seules les séries <c>is_tsa</c> sont proposées — le corpus contient aussi des
/// comptes rendus et des topogrammes, qu'analyser n'a aucun sens ;</item>
/// <item>une série inscrite au manifeste mais absente du disque est écartée. Proposer une
/// série qui échouera à l'analyse est pire que ne pas la proposer.</item>
/// </list>
/// </summary>
public class ManifestDatasetCatalog(IConfiguration config, ILogger<ManifestDatasetCatalog> logger)
    : IDatasetCatalog
{
    private readonly string _root = config["Dataset:Root"] ?? "/data/dataset";

    public Task<IReadOnlyList<DatasetSeriesDto>> ListSeriesAsync(CancellationToken ct = default)
    {
        var manifest = Path.Combine(_root, "manifest.csv");
        if (!File.Exists(manifest))
        {
            // Pas une erreur : un poste de développement sans corpus doit démarrer. Le
            // frontend traite une liste vide comme « indisponible » et garde sa liste locale.
            logger.LogWarning("Manifeste absent ({Path}) — aucune série proposée.", manifest);
            return Task.FromResult<IReadOnlyList<DatasetSeriesDto>>([]);
        }

        var lines = File.ReadAllLines(manifest);
        if (lines.Length < 2)
            return Task.FromResult<IReadOnlyList<DatasetSeriesDto>>([]);

        var columns = lines[0].Split(',');
        var series = new List<DatasetSeriesDto>();

        foreach (var line in lines.Skip(1))
        {
            ct.ThrowIfCancellationRequested();
            var row = ReadRow(columns, line);
            if (row is null || !string.Equals(row["is_tsa"], "True", StringComparison.OrdinalIgnoreCase))
                continue;

            var relative = $"{row["study_folder"]}/{row["series_uid"]}";
            if (!Directory.Exists(Path.Combine(_root, "scan", row["study_folder"], row["series_uid"])))
                continue;

            var description = row["series_description"];
            series.Add(new DatasetSeriesDto
            {
                // Le chemin relatif, et non `date_description` comme le faisait le serveur
                // de fixtures : cette forme-là n'est PAS unique. Sur les 135 séries TSA du
                // manifeste, sept paires la partagent — deux examens du même jour portant la
                // même description. La visionneuse s'en sert comme clé ; deux séries
                // indiscernables lui feraient afficher l'une pour l'autre. Le chemin, lui,
                // est unique par construction, et l'affichage passe de toute façon par
                // `label`.
                Id = relative,
                Label = $"CHU Nice — {description}, examen du {FormatDate(row["study_date"])}",
                Path = $"/data/dataset/scan/{relative}",
                SliceCount = int.TryParse(row["n_slices"], NumberStyles.Integer,
                                          CultureInfo.InvariantCulture, out var n) ? n : null,
                Description = description,
            });
        }

        logger.LogInformation("{Count} série(s) TSA proposée(s) depuis {Path}", series.Count, manifest);
        return Task.FromResult<IReadOnlyList<DatasetSeriesDto>>(series);
    }

    /// <summary>Une ligne du manifeste, ou <c>null</c> si elle ne s'aligne pas sur l'en-tête.</summary>
    private static Dictionary<string, string>? ReadRow(string[] columns, string line)
    {
        var cells = line.Split(',');
        if (cells.Length != columns.Length)
            return null;
        var row = new Dictionary<string, string>(columns.Length);
        for (var i = 0; i < columns.Length; i++)
            row[columns[i]] = cells[i];
        return row;
    }

    /// <summary>`20210118` -> `18/01/2021`. Rendue telle quelle si le format surprend.</summary>
    private static string FormatDate(string compact) =>
        compact.Length == 8
            ? $"{compact[6..]}/{compact[4..6]}/{compact[..4]}"
            : compact;
}
