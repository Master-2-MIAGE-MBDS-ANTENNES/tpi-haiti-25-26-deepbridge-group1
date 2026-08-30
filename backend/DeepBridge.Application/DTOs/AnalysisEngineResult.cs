using DeepBridge.Domain.ValueObjects;

namespace DeepBridge.Application.DTOs;

/// <summary>
/// Ce qu'un moteur d'analyse rend. <see cref="Warnings"/>, <see cref="ModelRequested"/> et
/// <see cref="ModelUsed"/> ne sont pas décoratifs : c'est par eux qu'un repli — poids
/// finetunés absents, mesure repliée sur un bouchon — devient visible à l'écran. Sans eux,
/// le worker annonce le repli dans sa réponse et l'information meurt dans l'adaptateur.
/// </summary>
public record AnalysisEngineResult(
    StenosisResult? RightCarotid,
    StenosisResult? LeftCarotid,
    double SuccessProbability,
    double ComplicationRisk,
    string Recommendation,
    string RecommendationRationale,
    string LlmReport,
    // Ajoutés en dernier : record positionnel, toute insertion ailleurs décalerait les appelants.
    string? ModelRequested = null,
    string? ModelUsed = null,
    IReadOnlyList<string>? Warnings = null);
