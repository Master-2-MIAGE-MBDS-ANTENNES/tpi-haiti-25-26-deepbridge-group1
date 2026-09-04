namespace DeepBridge.Domain.ValueObjects;

public record StenosisResult(
    double DStenosis,
    double DDistal,
    double DBulb,
    int NascetPercent,
    int EcstPercent,
    string Severity)
{
    // Les propriétés init-only redéfinies ici exécutent les gardes AVANT que l'instance
    // ne soit accessible — la validation est donc incontournable, y compris via `with`.
    public int NascetPercent { get; init; } = NascetPercent is >= 0 and <= 100
        ? NascetPercent
        : throw new ArgumentOutOfRangeException(nameof(NascetPercent), NascetPercent, "Doit être compris entre 0 et 100.");

    public int EcstPercent { get; init; } = EcstPercent is >= 0 and <= 100
        ? EcstPercent
        : throw new ArgumentOutOfRangeException(nameof(EcstPercent), EcstPercent, "Doit être compris entre 0 et 100.");

    public double DStenosis { get; init; } = DStenosis >= 0
        ? DStenosis
        : throw new ArgumentOutOfRangeException(nameof(DStenosis), DStenosis, "Le diamètre doit être positif.");

    public double DDistal { get; init; } = DDistal >= 0
        ? DDistal
        : throw new ArgumentOutOfRangeException(nameof(DDistal), DDistal, "Le diamètre doit être positif.");

    public double DBulb { get; init; } = DBulb >= 0
        ? DBulb
        : throw new ArgumentOutOfRangeException(nameof(DBulb), DBulb, "Le diamètre doit être positif.");
}
