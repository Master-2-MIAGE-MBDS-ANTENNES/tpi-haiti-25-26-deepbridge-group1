using System.Collections.Concurrent;
using System.Globalization;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Options;
using DeepBridge.Application.Ports;
using FellowOakDicom;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace DeepBridge.Infrastructure.Dataset;

/// <summary>
/// Le corpus lu sur le disque : le manifeste pour les séries du CHU, l'arborescence pour
/// celles que les médecins déposent.
///
/// **L'identifiant d'une série ne contient JAMAIS de barre oblique.** Il voyage dans un
/// segment d'URL (`/dataset/series/{id}/files`), et un `/` encodé en `%2F` y est décodé par
/// le routage avant d'être comparé : la route ne correspondrait plus. Les composants sont
/// donc joints par `~`, caractère non réservé (RFC 3986) et absent des noms d'études comme
/// des UID DICOM. L'identifiant reste lisible, ce qui compte pour déboguer un lien.
/// </summary>
public class ManifestDatasetCatalog : IDatasetCatalog
{
    private const string ScanRoot = "scan";
    private const string UploadRoot = "uploads";
    private const char Separator = '~';

    private readonly string _datasetRoot;
    private readonly string _uploadRoot;
    private readonly ILogger<ManifestDatasetCatalog> _logger;

    /// <summary>
    /// Index déjà lus. Lire les en-têtes de 1 355 coupes prend quelques secondes ; la
    /// visionneuse redemande le même index à chaque bascule de vue.
    ///
    /// La clé porte le nombre de fichiers du répertoire : une série DÉPOSÉE grandit pendant
    /// le dépôt, les lots arrivant par vingt. Sans cela, l'index lu au premier lot resterait
    /// servi jusqu'au redémarrage, et le médecin verrait vingt coupes sur mille.
    /// </summary>
    private readonly ConcurrentDictionary<string, SeriesIndexDto> _index = new();

    public ManifestDatasetCatalog(IOptions<DatasetOptions> datasetOptions,
                                  IOptions<StorageOptions> storageOptions,
                                  ILogger<ManifestDatasetCatalog> logger)
    {
        _datasetRoot = datasetOptions.Value.Root;
        // MÊME clé que `LocalFileStorageService` : deux valeurs différentes feraient écrire
        // les dépôts à un endroit et les chercher à un autre.
        _uploadRoot = storageOptions.Value.DicomBasePath;
        _logger = logger;
    }

    // ── Liste ────────────────────────────────────────────────────────────────

    public Task<IReadOnlyList<DatasetSeriesDto>> ListSeriesAsync(CancellationToken ct = default)
    {
        var series = new List<DatasetSeriesDto>();
        series.AddRange(FromManifest(ct));
        series.AddRange(FromUploads(ct));
        _logger.LogInformation("{Count} série(s) proposée(s) — corpus et dépôts confondus",
                               series.Count);
        return Task.FromResult<IReadOnlyList<DatasetSeriesDto>>(series);
    }

    /// <summary>
    /// Les séries du corpus CHU, décrites par `manifest.csv`.
    ///
    /// Seules les séries `is_tsa` sont proposées — le corpus contient aussi des comptes
    /// rendus et des topogrammes, qu'analyser n'a aucun sens. Une série inscrite au
    /// manifeste mais absente du disque est écartée : proposer une série qui échouera à
    /// l'analyse est pire que ne pas la proposer.
    /// </summary>
    private IEnumerable<DatasetSeriesDto> FromManifest(CancellationToken ct)
    {
        var manifest = Path.Combine(_datasetRoot, "manifest.csv");
        if (!File.Exists(manifest))
        {
            _logger.LogWarning("Manifeste absent ({Path}) — aucune série du corpus.", manifest);
            yield break;
        }

        var lines = File.ReadAllLines(manifest);
        if (lines.Length < 2) yield break;
        var columns = lines[0].TrimStart('﻿').Split(',');

        foreach (var line in lines.Skip(1))
        {
            ct.ThrowIfCancellationRequested();
            var row = ReadRow(columns, line);
            if (row is null || !string.Equals(row["is_tsa"], "True", StringComparison.OrdinalIgnoreCase))
                continue;

            var study = row["study_folder"];
            var uid = row["series_uid"];
            if (!Directory.Exists(Path.Combine(_datasetRoot, "scan", study, uid)))
                continue;

            var description = row["series_description"];
            yield return new DatasetSeriesDto
            {
                Id = Identifier(ScanRoot, study, uid),
                Label = $"CHU Nice — {description}, examen du {FormatDate(row["study_date"])}",
                Path = $"/data/dataset/scan/{study}/{uid}",
                FilesUrl = $"/dataset/files/{ScanRoot}/{study}/{uid}",
                SliceCount = int.TryParse(row["n_slices"], NumberStyles.Integer,
                                          CultureInfo.InvariantCulture, out var n) ? n : null,
                Description = description,
            };
        }
    }

    /// <summary>
    /// Les séries déposées depuis l'interface, un répertoire par dépôt.
    ///
    /// Pas de manifeste ici, et c'est normal : elles viennent d'arriver. Le compte de
    /// coupes est celui du disque à l'instant de l'appel — une série encore en cours de
    /// dépôt s'affiche avec ce qu'elle a, plutôt que d'être invisible jusqu'à la fin.
    /// </summary>
    private IEnumerable<DatasetSeriesDto> FromUploads(CancellationToken ct)
    {
        if (!Directory.Exists(_uploadRoot)) yield break;

        foreach (var patientDir in Directory.EnumerateDirectories(_uploadRoot))
        {
            foreach (var seriesDir in Directory.EnumerateDirectories(patientDir))
            {
                ct.ThrowIfCancellationRequested();
                var count = Directory.EnumerateFiles(seriesDir, "*.dcm").Count();
                if (count == 0) continue;

                var patient = Path.GetFileName(patientDir);
                var folder = Path.GetFileName(seriesDir);
                yield return new DatasetSeriesDto
                {
                    Id = Identifier(UploadRoot, patient, folder),
                    Label = $"Dépôt — {folder}",
                    // Le chemin que voit le WORKER, et donc celui qu'attend `POST /analysis`.
                    Path = $"/data/uploads/dicom/{patient}/{folder}",
                    FilesUrl = $"/dataset/files/{UploadRoot}/{patient}/{folder}",
                    SliceCount = count,
                    Description = "série déposée",
                };
            }
        }
    }

    // ── Index d'une série ────────────────────────────────────────────────────

    public Task<SeriesIndexDto?> GetSeriesIndexAsync(string seriesId, CancellationToken ct = default)
    {
        var folder = ResolveSeriesDirectory(seriesId, out var root, out var relative);
        if (folder is null) return Task.FromResult<SeriesIndexDto?>(null);

        // Recherche récursive : le corpus CHU Nice est extrait avec des sous-dossiers
        // intermédiaires (study_uid/study_uid/series_uid/) que le manifeste n'expose pas.
        // Un `GetFiles` non récursif retournerait 0 fichier sur le niveau supérieur.
        var files = Directory.GetFiles(folder, "*.dcm", SearchOption.AllDirectories);
        // Le nombre de fichiers fait partie de la clé : un dépôt en cours invalide ainsi
        // son propre index, sans horloge ni invalidation explicite.
        var key = $"{seriesId}#{files.Length}";
        if (_index.TryGetValue(key, out var cached))
            return Task.FromResult<SeriesIndexDto?>(cached);

        var slicesBag = new ConcurrentBag<SliceDto>();
        string? seriesUid = null;
        var uidLock = new object();

        Parallel.ForEach(files, new ParallelOptions
        {
            CancellationToken        = ct,
            MaxDegreeOfParallelism   = Environment.ProcessorCount,
        }, file =>
        {
            try
            {
                // En-têtes seuls : les pixels d'une série cervicale pèsent plusieurs
                // centaines de mégaoctets, et l'index n'en a aucun besoin.
                var ds = DicomFile.Open(file, FileReadOption.SkipLargeTags).Dataset;
                var uid = ds.GetSingleValueOrDefault(DicomTag.SeriesInstanceUID, (string?)null);
                if (uid is not null)
                    lock (uidLock) { seriesUid ??= uid; }
                slicesBag.Add(new SliceDto
                {
                    // Chemin relatif depuis le répertoire de série, barres obliques forward :
                    // `files_url/{name}` forme une URL valide même si le fichier est imbriqué.
                    Name = Path.GetRelativePath(folder, file).Replace('\\', '/'),
                    SopInstanceUid = ds.GetSingleValueOrDefault(DicomTag.SOPInstanceUID, (string?)null),
                    InstanceNumber = ds.GetSingleValueOrDefault(DicomTag.InstanceNumber, 0),
                    Z = ds.TryGetValues<double>(DicomTag.ImagePositionPatient, out var pos)
                        && pos.Length >= 3 ? pos[2] : null,
                });
            }
            catch (Exception exc) when (exc is DicomFileException or IOException)
            {
                // Le répertoire contient aussi des `.tmp` et des fichiers illisibles.
                // Une coupe qu'on ne sait pas lire est écartée, pas fatale.
                _logger.LogDebug(exc, "Coupe ignorée : {File}", file);
            }
        });

        var slices = slicesBag.ToList();

        // Tri sur la position ANATOMIQUE quand elle existe, jamais sur le nom de fichier :
        // `<préfixe>.1.dcm`, `.10`, `.100` se suivent lexicographiquement, et les coupes
        // seraient mélangées sans qu'aucune erreur ne le dise.
        var byZ = slices.Count > 0 && slices.All(s => s.Z is not null);
        var ordered = byZ
            ? slices.OrderBy(s => s.Z!.Value).ToList()
            : slices.OrderBy(s => s.InstanceNumber).ToList();

        var index = new SeriesIndexDto
        {
            SeriesInstanceUid = seriesUid,
            FilesUrl = $"/dataset/files/{root}/{relative}",
            SortedBy = byZ ? "z" : "instance_number",
            Slices = ordered,
        };
        _index[key] = index;
        return Task.FromResult<SeriesIndexDto?>(index);
    }

    // ── Résolution de chemin ─────────────────────────────────────────────────

    public string? ResolveSlicePath(string relativePath)
    {
        var parts = relativePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length < 2) return null;
        var baseDir = BaseDirectoryOf(parts[0]);
        if (baseDir is null) return null;

        var candidate = Path.GetFullPath(Path.Combine(baseDir, Path.Combine(parts[1..])));
        // Confinement : `Path.GetFullPath` a déjà résolu les `..`, on vérifie donc que le
        // résultat est bien SOUS la racine. Sans ce test, `../../etc/passwd` sortirait.
        var root = Path.GetFullPath(baseDir) + Path.DirectorySeparatorChar;
        if (!candidate.StartsWith(root, StringComparison.Ordinal)) return null;
        if (!candidate.EndsWith(".dcm", StringComparison.OrdinalIgnoreCase)) return null;
        return File.Exists(candidate) ? candidate : null;
    }

    // ── Outillage ────────────────────────────────────────────────────────────

    private static string Identifier(params string[] parts) => string.Join(Separator, parts);

    private string? BaseDirectoryOf(string root) => root switch
    {
        ScanRoot => Path.Combine(_datasetRoot, "scan"),
        UploadRoot => _uploadRoot,
        _ => null,
    };

    /// <summary>Le répertoire d'une série depuis son identifiant, ou <c>null</c>.</summary>
    private string? ResolveSeriesDirectory(string seriesId, out string root, out string relative)
    {
        root = string.Empty;
        relative = string.Empty;
        var parts = seriesId.Split(Separator, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length != 3) return null;
        // Chaque composant reste un NOM de dossier : un identifiant fabriqué ne compose pas
        // de chemin. La vérification de confinement plus bas ferme le reste.
        if (parts.Skip(1).Any(p => p != Path.GetFileName(p))) return null;

        var baseDir = BaseDirectoryOf(parts[0]);
        if (baseDir is null) return null;
        root = parts[0];
        relative = $"{parts[1]}/{parts[2]}";
        var folder = Path.Combine(baseDir, parts[1], parts[2]);
        return Directory.Exists(folder) ? folder : null;
    }

    private static Dictionary<string, string>? ReadRow(string[] columns, string line)
    {
        var cells = line.Split(',');
        if (cells.Length != columns.Length) return null;
        var row = new Dictionary<string, string>(columns.Length);
        for (var i = 0; i < columns.Length; i++) row[columns[i]] = cells[i];
        return row;
    }

    /// <summary>`20210118` -> `18/01/2021`. Rendue telle quelle si le format surprend.</summary>
    private static string FormatDate(string compact) =>
        compact.Length == 8 ? $"{compact[6..]}/{compact[4..6]}/{compact[..4]}" : compact;
}
