namespace DeepBridge.Application.Ports;

/// <summary>
/// Le worker refuse l'invite parce qu'une analyse tourne — la mémoire est déjà prise.
///
/// Distincte d'une panne : le service marche, c'est l'état du moment qui s'y oppose. Elle
/// existe pour que l'API rende 409 et non 503, et que le frontend puisse dire au médecin
/// de réessayer plutôt que d'annoncer une indisponibilité.
/// </summary>
public sealed class SegmentationBusyException(string message) : Exception(message);
