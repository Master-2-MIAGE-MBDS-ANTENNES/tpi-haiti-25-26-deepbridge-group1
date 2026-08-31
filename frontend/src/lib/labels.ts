/**
 * Traductions d'affichage.
 *
 * Les valeurs traduites ici sont des IDENTIFIANTS côté serveur — `mild`, `moderate`,
 * `severe` viennent de `domain/stenosis.py` et voyagent dans l'API, la base et les tests.
 * On les traduit donc au DERNIER moment, à l'affichage, et jamais à la source : renommer
 * la valeur casserait le contrat sans rien gagner.
 */

const SEVERITY_LABELS: Record<string, string> = {
  mild: "légère",
  moderate: "modérée",
  severe: "sévère",
};

/** Gradation en français. Rend la valeur telle quelle si elle est inconnue — mieux vaut
 *  afficher `mild` qu'une case vide le jour où le domaine gagne un palier. */
export function severityLabel(severity: string): string {
  return SEVERITY_LABELS[severity.toLowerCase()] ?? severity;
}
