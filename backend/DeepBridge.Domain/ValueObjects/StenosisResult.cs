namespace DeepBridge.Domain.ValueObjects;

public record StenosisResult(
    double DStenosis,
    double DDistal,
    double DBulb,
    int NascetPercent,
    int EcstPercent,
    string Severity
);
