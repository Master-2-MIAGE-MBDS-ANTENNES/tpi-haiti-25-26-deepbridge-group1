namespace DeepBridge.Domain.Enums;

/// <summary>
/// Modèle de segmentation utilisé pour une analyse.
/// Une analyse = un modèle : comparer les deux revient à créer deux analyses.
/// </summary>
public enum ModelVariant
{
    Base,
    FineTuned
}
