using System.Text.Json.Serialization;

namespace DeepBridge.Application.DTOs;

/// <summary>Ce qu'une révision de masque produit : un fichier de plus, et une mesure refaite.</summary>
public record MaskRevisionDto
{
    /// <summary>Numéro d'ordre. Une révision s'ajoute, elle ne remplace jamais la mesure machine.</summary>
    [JsonPropertyName("revision")]
    public required int Revision { get; init; }

    [JsonPropertyName("file")]
    public required string File { get; init; }

    [JsonPropertyName("author")]
    public required string Author { get; init; }

    [JsonPropertyName("created_at")]
    public required string CreatedAt { get; init; }

    /// <summary>
    /// Diamètres et NASCET par côté, refaits sur le masque corrigé. Un côté que le médecin
    /// a laissé vide est rendu non mesurable avec son motif, et non recopié depuis la
    /// mesure machine : recopier ferait passer une correction pour une confirmation.
    /// </summary>
    [JsonPropertyName("measurements")]
    public required Dictionary<string, MaskRevisionSide> Measurements { get; init; }
}

public record MaskRevisionSide
{
    [JsonPropertyName("measurable")]
    public bool Measurable { get; init; }

    [JsonPropertyName("reason")]
    public string? Reason { get; init; }

    /// <summary>
    /// Réserves de la remesure : trous SUBSISTANTS du masque corrigé, et diamètre au
    /// plancher de résolution. Sans ce champ, le médecin voyait combien de coupes la
    /// propagation avait écrites, jamais si le décrochage était refermé.
    /// Le relais désérialise dans ce record : un champ absent d'ici est jeté en silence.
    /// </summary>
    [JsonPropertyName("warnings")]
    public IReadOnlyList<string> Warnings { get; init; } = [];

    [JsonPropertyName("d_stenosis")]
    public double? DStenosis { get; init; }

    [JsonPropertyName("d_distal")]
    public double? DDistal { get; init; }

    [JsonPropertyName("d_bulb")]
    public double? DBulb { get; init; }

    [JsonPropertyName("nascet_percent")]
    public int? NascetPercent { get; init; }

    [JsonPropertyName("ecst_percent")]
    public int? EcstPercent { get; init; }

    [JsonPropertyName("severity")]
    public string? Severity { get; init; }
}
