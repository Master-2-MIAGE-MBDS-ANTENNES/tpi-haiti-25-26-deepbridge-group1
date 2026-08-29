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
