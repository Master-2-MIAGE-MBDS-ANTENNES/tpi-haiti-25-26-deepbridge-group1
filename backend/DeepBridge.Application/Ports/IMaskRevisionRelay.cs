using DeepBridge.Application.DTOs;

namespace DeepBridge.Application.Ports;

/// <summary>
/// Transmet au worker un masque corrigé par le médecin, et rend la mesure refaite dessus.
///
/// C'est un RELAIS et non une écriture : <c>/data/outputs</c> est monté en lecture seule
/// dans le conteneur de l'API, en écriture dans celui du worker. Les droits encodent la
/// propriété — le worker produit les masques, l'API les sert — et une révision est un
/// masque. Le worker possède par ailleurs la chaîne de mesure : remesurer là-bas garantit
/// que la révision et l'analyse d'origine partagent le même recadrage, donc qu'elles sont
/// comparables.
/// </summary>
public interface IMaskRevisionRelay
{
    Task<MaskRevisionDto> SubmitAsync(
        Guid analysisId,
        Guid patientId,
        string dicomPath,
        string modelVariant,
        string author,
        Stream segment,
        string fileName,
        CancellationToken ct = default);
}
