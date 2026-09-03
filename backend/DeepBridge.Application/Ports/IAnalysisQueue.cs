namespace DeepBridge.Application.Ports;

/// <summary>
/// Met une analyse en file d'attente pour traitement asynchrone.
/// L'implémentation courante est en mémoire (AnalysisProcessorService) ; ce port permet
/// de la remplacer par un broker (RabbitMQ, …) sans toucher à la couche API.
/// </summary>
public interface IAnalysisQueue
{
    /// <returns>false si la file est pleine (renvoyer 503 à l'appelant).</returns>
    bool TryEnqueue(Guid analysisId);
}
