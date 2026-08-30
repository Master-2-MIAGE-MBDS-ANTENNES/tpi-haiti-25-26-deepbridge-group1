"""Le port de mesure : ce que le worker attend d'un mesureur de diamètres.

Déclaré en `Protocol`, donc un adaptateur n'hérite de rien — il lui suffit d'exposer ces
trois membres. `analyze()` ne connaît plus la façon dont les diamètres sont obtenus,
seulement le fait qu'on sache les obtenir.
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

Side = Literal["right", "left"]


@runtime_checkable
class DiameterMeasurer(Protocol):
    """Rend (d_stenosis, d_distal, d_bulb) en millimètres pour une carotide."""

    name: str

    def available(self) -> tuple[bool, str]:
        """(utilisable, motif). Le motif nomme ce qui manque, il ne dit jamais juste non."""
        ...

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        ...

    def measure_sides(self, dicom_path: str,
                      variant: str = "base") -> dict[Side, tuple[float, float, float]]:
        """Les deux côtés en une passe — le chemin d'une analyse complète.

        Séparé de `measure` parce que la granularité par côté coûte cher : la lecture de la
        série et le recadrage se refont à chaque appel. Mesuré sur le corpus, une analyse en
        deux appels culmine à 7,65 Go contre 4,96 pour un seul côté.
        """
        ...
