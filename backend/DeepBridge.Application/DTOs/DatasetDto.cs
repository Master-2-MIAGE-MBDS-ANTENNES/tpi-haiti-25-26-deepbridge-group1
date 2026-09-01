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

    /// <summary>
    /// Préfixe d'URL des coupes. La visionneuse compose `wadouri:{api}{files_url}/{nom}`,
    /// un identifiant par coupe. Il était OMIS jusqu'ici, faute de route pour le servir :
    /// publier une URL qui rend 404 aurait rendu la visionneuse pire qu'avec son repli.
    /// </summary>
    [JsonPropertyName("files_url")]
    public required string FilesUrl { get; init; }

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


/// <summary>
/// Une coupe dans l'index d'une série.
///
/// Le `SOPInstanceUID` n'est pas décoratif : c'est par lui qu'un DICOM SEG se rattache à
/// ses coupes sources, à la lecture comme à l'écriture d'une révision (B2). Le nom du
/// répertoire de série porte un AUTRE identifiant que le `SeriesInstanceUID` réel — rien
/// dans l'arborescence ne permet de deviner la correspondance.
/// </summary>
public record SliceDto
{
    [JsonPropertyName("name")]
    public required string Name { get; init; }

    [JsonPropertyName("sop_instance_uid")]
    public string? SopInstanceUid { get; init; }

    [JsonPropertyName("instance_number")]
    public int InstanceNumber { get; init; }

    /// <summary>Position axiale réelle, en millimètres. `null` si la coupe ne la porte pas.</summary>
    [JsonPropertyName("z")]
    public double? Z { get; init; }
}

/// <summary>
/// Un point d'invite pour la segmentation interactive MedSAM2.
/// </summary>
public record SegmentPromptPointDto
{
    [JsonPropertyName("x")]
    public required int X { get; init; }

    [JsonPropertyName("y")]
    public required int Y { get; init; }

    [JsonPropertyName("positive")]
    public bool Positive { get; init; } = true;
}

/// <summary>
/// Requête transmise au worker ML pour segmenter une coupe guidée par des points ou une boîte.
/// </summary>
public record SegmentPromptRequestDto
{
    /// <summary>
    /// L'analyse ouverte. Le chemin de la série en est DÉDUIT côté serveur.
    ///
    /// Le navigateur envoyait autrefois <c>series_path</c> directement, et le relais le
    /// transmettait tel quel : un utilisateur authentifié pouvait désigner n'importe
    /// quelle série montée sous /data. Tous sont des soignants, donc l'enjeu restait
    /// mesuré — mais le chemin n'a aucune raison de transiter par le client, et le
    /// changer une fois plusieurs appelants en place aurait coûté plus cher.
    /// </summary>
    [JsonPropertyName("analysis_id")]
    public required Guid AnalysisId { get; init; }

    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("segment_index")]
    public int SegmentIndex { get; init; } = 1;

    [JsonPropertyName("points")]
    public IReadOnlyList<SegmentPromptPointDto> Points { get; init; } = [];

    [JsonPropertyName("box")]
    public IReadOnlyList<int>? Box { get; init; }
}

/// <summary>
/// Ce que l'API envoie au worker. Distinct de la requête du client : le client désigne une
/// ANALYSE, le worker attend un CHEMIN. La traduction est le rôle du relais, et c'est elle
/// qui empêche le navigateur de désigner une série arbitraire.
/// </summary>
public record SegmentPromptWorkerRequestDto
{
    [JsonPropertyName("series_path")]
    public required string SeriesPath { get; init; }

    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("segment_index")]
    public int SegmentIndex { get; init; } = 1;

    [JsonPropertyName("points")]
    public IReadOnlyList<SegmentPromptPointDto> Points { get; init; } = [];

    [JsonPropertyName("box")]
    public IReadOnlyList<int>? Box { get; init; }
}

/// <summary>
/// Masque d'une coupe, encodé en RLE pour éviter un JSON de 262 144 entiers.
/// </summary>
public record SegmentPromptResponseDto
{
    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("rows")]
    public required int Rows { get; init; }

    [JsonPropertyName("columns")]
    public required int Columns { get; init; }

    [JsonPropertyName("segment_index")]
    public required int SegmentIndex { get; init; }

    [JsonPropertyName("rle")]
    public required IReadOnlyList<int> Rle { get; init; }

    [JsonPropertyName("model")]
    public required string Model { get; init; }

    [JsonPropertyName("model_version")]
    public required string ModelVersion { get; init; }
}

/// <summary>
/// Propager une invite MedSAM2 sur les coupes voisines — le chantier B de
/// docs/medsam2-suite.md.
///
/// Le décrochage du masque à la bifurcation fait 17 coupes d'un côté, 14 de l'autre :
/// autant de clics sans cette route. Comme <see cref="SegmentPromptRequestDto"/>, le
/// client désigne une ANALYSE, jamais un chemin.
/// </summary>
public record SegmentPropagateRequestDto
{
    [JsonPropertyName("analysis_id")]
    public required Guid AnalysisId { get; init; }

    /// <summary>La coupe où le médecin a cliqué. Elle reçoit un masque, elle aussi.</summary>
    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("segment_index")]
    public int SegmentIndex { get; init; } = 1;

    [JsonPropertyName("points")]
    public IReadOnlyList<SegmentPromptPointDto> Points { get; init; } = [];

    [JsonPropertyName("box")]
    public IReadOnlyList<int>? Box { get; init; }

    /// <summary>
    /// <c>forward</c> ou <c>backward</c>, dans l'ordre de l'index de série — celui-là
    /// même que le médecin fait défiler. Le worker refuse toute autre valeur.
    /// </summary>
    [JsonPropertyName("direction")]
    public string Direction { get; init; } = "forward";

    /// <summary>Coupes à propager APRÈS celle de l'invite. Le worker plafonne à 32.</summary>
    [JsonPropertyName("slice_count")]
    public int SliceCount { get; init; } = 16;
}

/// <summary>
/// Ce que l'API envoie au worker : le CHEMIN de la série, déduit de l'analyse.
/// </summary>
public record SegmentPropagateWorkerRequestDto
{
    [JsonPropertyName("series_path")]
    public required string SeriesPath { get; init; }

    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("segment_index")]
    public int SegmentIndex { get; init; } = 1;

    [JsonPropertyName("points")]
    public IReadOnlyList<SegmentPromptPointDto> Points { get; init; } = [];

    [JsonPropertyName("box")]
    public IReadOnlyList<int>? Box { get; init; }

    [JsonPropertyName("direction")]
    public string Direction { get; init; } = "forward";

    [JsonPropertyName("slice_count")]
    public int SliceCount { get; init; } = 16;
}

/// <summary>
/// Le masque d'une coupe, DÉSIGNÉ PAR SON UID et non par un rang.
///
/// Le rang obligerait le navigateur à refaire l'arithmétique de la fenêtre pour savoir
/// quelle coupe reçoit quel masque ; une divergence d'un cran les décalerait tous sans
/// lever d'erreur.
/// </summary>
public record PropagatedSliceDto
{
    [JsonPropertyName("sop_instance_uid")]
    public required string SopInstanceUid { get; init; }

    [JsonPropertyName("rows")]
    public required int Rows { get; init; }

    [JsonPropertyName("columns")]
    public required int Columns { get; init; }

    [JsonPropertyName("rle")]
    public required IReadOnlyList<int> Rle { get; init; }
}

/// <summary>
/// Les masques rendus par une propagation. Les coupes que le modèle n'a pas atteintes
/// sont ABSENTES de la liste, et non rendues vides : un masque vide effacerait ce que le
/// médecin a déjà corrigé sur cette coupe.
/// </summary>
public record SegmentPropagateResponseDto
{
    [JsonPropertyName("segment_index")]
    public required int SegmentIndex { get; init; }

    [JsonPropertyName("slices")]
    public required IReadOnlyList<PropagatedSliceDto> Slices { get; init; }

    [JsonPropertyName("model")]
    public required string Model { get; init; }

    [JsonPropertyName("model_version")]
    public required string ModelVersion { get; init; }
}

/// <summary>
/// L'index d'une série : l'ordre d'empilement et le rattachement des coupes.
///
/// La visionneuse ne peut déduire ni l'un ni l'autre. Les fichiers s'appellent
/// `&lt;préfixe&gt;.&lt;n&gt;.dcm` et le tri lexicographique donne `.1, .10, .100` — les coupes
/// seraient mélangées.
/// </summary>
public record SeriesIndexDto
{
    [JsonPropertyName("series_instance_uid")]
    public string? SeriesInstanceUid { get; init; }

    [JsonPropertyName("files_url")]
    public required string FilesUrl { get; init; }

    /// <summary>`z` quand toutes les coupes portent leur position, `instance_number` sinon.</summary>
    [JsonPropertyName("sorted_by")]
    public required string SortedBy { get; init; }

    [JsonPropertyName("slices")]
    public required IReadOnlyList<SliceDto> Slices { get; init; }
}
