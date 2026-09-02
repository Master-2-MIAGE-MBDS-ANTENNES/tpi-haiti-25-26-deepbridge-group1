"""Le port de mesure : ce que le worker attend d'un mesureur de diamètres.

Déclaré en `Protocol`, donc un adaptateur n'hérite de rien — il lui suffit d'exposer ces
membres. `analyze()` ne connaît plus la façon dont les diamètres sont obtenus, seulement le
fait qu'on sache les obtenir.
"""

from __future__ import annotations

import dataclasses
import pathlib
from typing import Any, Literal, Protocol, runtime_checkable

Side = Literal["right", "left"]


@dataclasses.dataclass(frozen=True)
class OutputRequest:
    """Demande d'écriture du lot de sorties : où, et sous quel titre.

    Passée à la mesure plutôt qu'à une seconde passe, et c'est LE choix de conception de
    ce port. Écrire le lot exige la segmentation ; la mesure vient de la calculer. Un port
    séparé la relirait depuis le cache, soit une passe de plus sur des masques de plusieurs
    centaines de mégaoctets, pour un résultat identique. C'est le même raisonnement qui a
    fait naître `measure_sides` : la granularité coûte cher ici.

    Ce que ce port ne fait PAS : rendre la segmentation ou le volume à l'appelant. Les
    exposer ferait vivre un tableau de 0,7 Go dans plusieurs cadres d'appel à la fois, ce
    qui est exactement ce qui faisait tuer le conteneur avant le correctif de pic mémoire.
    """

    analysis_id: str
    patient_id: str
    dest_root: str = "/data/outputs"
    display_name: str = ""

    @property
    def destination(self) -> str:
        """`{dest_root}/{patient_id}/analyses` — `build()` y ajoute l'identifiant d'analyse.

        La hiérarchie est celle qu'attend `AnalysisOutputEndpoints.OutputDirectory` côté
        .NET. Les deux doivent la composer pareil, sinon l'API sert un dossier vide.
        """
        return str(pathlib.Path(self.dest_root) / self.patient_id / "analyses")


@dataclasses.dataclass
class SidesMeasurement:
    """Les deux côtés mesurés, et ce que l'écriture du lot a donné.

    `warnings` n'est pas décoratif : un lot non écrit doit se voir. Une analyse dont le
    rapport manque sans que personne ne le dise ressemble à une analyse réussie.
    """

    sides: dict[Side, tuple[float, float, float] | None]
    warnings: list[str] = dataclasses.field(default_factory=list)
    bundle: dict[str, Any] | None = None


@runtime_checkable
class DiameterMeasurer(Protocol):
    """Rend (d_stenosis, d_distal, d_bulb) en millimètres pour une carotide."""

    name: str

    def available(self) -> tuple[bool, str]:
        """(utilisable, motif). Le motif nomme ce qui manque, il ne dit jamais juste non."""
        ...

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        ...

    def measure_sides(self, dicom_path: str, variant: str = "base",
                      outputs: OutputRequest | None = None) -> SidesMeasurement:
        """Les deux côtés en une passe — le chemin d'une analyse complète.

        Séparé de `measure` parce que la granularité par côté coûte cher : la lecture de la
        série et le recadrage se refont à chaque appel. Mesuré sur le corpus, une analyse en
        deux appels culmine à 7,65 Go contre 4,96 pour un seul côté.

        `outputs` absent : on mesure sans rien écrire. C'est le cas des sondes du contrôle
        d'intégration, qui n'ont pas de patient et n'ont donc rien à déposer.
        """
        ...
