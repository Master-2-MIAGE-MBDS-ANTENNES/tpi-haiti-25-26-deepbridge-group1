using System.Text.Json.Serialization;

namespace DeepBridge.Application.DTOs;

/// <summary>
/// Une série DICOM du corpus, proposée à l'analyse et à la visionneuse.
///
/// Les noms JSON sont épinglés un par un : ce contrat est figé côté frontend
/// (<c>DatasetSeries</c> dans <c>frontend/src/services/api.ts</c>) et il a d'abord été
/// servi par <c>ml/tools/fixture_server.py</c>. Le laisser dépendre de la conversion
/// automatique ferait dépendre l'interface d'un détail de sérialisation.
/// </summary>
public record DatasetSeriesDto
{
    /// <summary>Identifiant lisible, stable tant que le manifeste ne bouge pas.</summary>
    [JsonPropertyName("id")]
    public required string Id { get; init; }

    [JsonPropertyName("label")]
    public required string Label { get; init; }

    /// <summary>
    /// SeriesInstanceUID réel, lu dans la première coupe. Le nom du répertoire en porte un
    /// AUTRE : sans cette lecture, rien ne relierait un DICOM SEG à sa série source. Il
    /// demande d'ouvrir un fichier DICOM, ce que l'API ne sait pas encore faire — d'où
    /// <c>null</c>, que le frontend accepte déjà.
    /// </summary>
    [JsonPropertyName("series_instance_uid")]
    public string? SeriesInstanceUid { get; init; }

    /// <summary>Chemin tel que le worker ML le voit. C'est lui qu'attend <c>POST /analysis</c>.</summary>
    [JsonPropertyName("path")]
    public required string Path { get; init; }

    [JsonPropertyName("n_slices")]
    public int? SliceCount { get; init; }

    [JsonPropertyName("desc")]
    public string? Description { get; init; }
}

/// <summary>
/// Disponibilité de la segmentation interactive, relayée depuis le worker ML.
/// <c>Reason</c> porte le motif exact : c'est lui que l'écran affiche, plutôt qu'un
/// « indisponible » sans explication.
/// </summary>
public record SegmentationStatusDto
{
    [JsonPropertyName("available")]
    public required bool Available { get; init; }

    [JsonPropertyName("reason")]
    public required string Reason { get; init; }

    [JsonPropertyName("model")]
    public string? Model { get; init; }
}
