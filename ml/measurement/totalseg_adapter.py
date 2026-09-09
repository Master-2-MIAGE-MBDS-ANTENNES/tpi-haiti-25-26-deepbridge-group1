"""Mesureur réel : TotalSegmentator, puis sphère inscrite sur le volume cervical.

Il ne réimplémente rien. La chaîne existe déjà et a été éprouvée dans les notebooks 02 et
04 ; cet adaptateur l'appelle dans l'ordre — lecture de la série, bornage du cou,
segmentation, profil de diamètre, choix des trois points.

La chaîne vit dans `ml/imaging/`, copié par l'image depuis le 30 août. L'import reste
tardif : `totalsegmentator` n'est pas installé par défaut — il tire torch et nnU-Net — donc
l'adaptateur se déclare indisponible en nommant ce qui manque, plutôt que de faire échouer
le worker au démarrage.
"""

from __future__ import annotations

import logging
import os

from domain.stenosis import side_adjective
from models import TotalSegmentatorSegmenter

from .ports import OutputRequest, Side, SidesMeasurement

logger = logging.getLogger("deepbridge.ml")


class TotalSegmentatorMeasurer:
    """Mesure réelle. Indisponible tant que la chaîne de `ml/tools/` n'est pas importable."""

    name = "totalsegmentator"

    def __init__(self, derived_root: str = "/data/derived",
                 segmenter: TotalSegmentatorSegmenter | None = None,
                 device: str | None = None) -> None:
        self.derived_root = derived_root
        self.segmenter = segmenter or TotalSegmentatorSegmenter()
        # `ml/imaging/totalseg.py` prend `mps` par défaut : c'est juste sur le poste de
        # développement, et faux dans un conteneur Linux, où Apple Metal n'existe pas. Le
        # choix se fait donc ICI, à la composition, plutôt que d'être figé dans la chaîne —
        # les notebooks continuent d'utiliser `mps` sans rien passer.
        self.device = device or os.environ.get("DEEPBRIDGE_TOTALSEG_DEVICE", "cpu")

    def _chain(self):
        """Import tardif : l'absence des dépendances ne doit pas empêcher le worker de démarrer."""
        from imaging import carotid_measure, dicom_volume, neck_bounds, totalseg
        return dicom_volume, neck_bounds, carotid_measure, totalseg

    def available(self) -> tuple[bool, str]:
        try:
            self._chain()
        except ImportError as exc:
            return False, (f"chaîne de mesure non importable : {exc.name} absent de "
                           f"l'environnement du worker")
        ready, reason = self.segmenter.available()
        if not ready:
            return False, reason
        return True, f"{reason}, puis sphère inscrite sur le volume cervical"

    def measure_sides(self, dicom_path: str, variant: str = "base",
                      outputs: OutputRequest | None = None) -> SidesMeasurement:
        """Les DEUX côtés en UNE passe. C'est le chemin normal d'une analyse.

        Mesurer côté par côté rechargeait la série et refaisait le recadrage à chaque appel,
        donc deux volumes cervicaux coexistaient : mesuré à 7,65 Go pour une analyse
        complète, contre 4,96 Go pour un seul côté — assez pour faire tuer le worker. Le
        diagramme l'annonçait comme « à replier si le temps d'analyse devient un sujet » ;
        c'est devenu un sujet, et par la mémoire avant le temps.
        """
        import pathlib

        dicom_volume, neck_bounds, carotid_measure, totalseg = self._chain()

        series = dicom_volume.load_series(dicom_path)
        z, air = neck_bounds.air_profile(series)
        bounds = neck_bounds.find_neck(z, air)
        if not bounds.valid:
            raise ValueError("Bornage cervical impossible : " + " | ".join(bounds.warnings))

        kept = neck_bounds.crop_indices(series, bounds)
        spacing = (series.spacing_z, *series.pixel_spacing)
        # Même clé de cache que `ml/tools/feature_table.py` : le dossier d'ÉTUDE, pas l'UID
        # de série. Sinon une inférence lancée ici ne réutiliserait pas les masques déjà
        # calculés par l'outillage, et réciproquement.
        cache = pathlib.Path(self.derived_root) / pathlib.Path(dicom_path).parent.name
        # Le volume est passé SOUS FORME D'APPELABLE, à dessein : nommé ici, il resterait
        # référencé par ce cadre pendant toute l'inférence. Construit dans `segment`, il n'a
        # qu'une référence et y est libéré dès le NIfTI écrit. `keep_by_task=False` : les
        # masques avant fusion ne servent qu'à `annotation_kit`, pas à la mesure.
        seg = self.segmenter.segment(lambda: series.volume(kept), spacing,
                                     float(series.z[kept[0]]), cache,
                                     device=self.device, keep_by_task=False)
        if seg is None:
            # Le motif exact — inférence en échec, cache périmé conservé, TotalSegmentator
            # absent — est journalisé par la chaîne. On ne l'invente pas ici : un message
            # qui affirme une cause qu'il ne connaît pas envoie chercher au mauvais endroit.
            raise ValueError(
                "Segmentation indisponible : ni inférence ni cache exploitable. "
                f"Cache de cette étude : {cache}. La cause est dans le journal du worker.")
        # Les réserves de la SEGMENTATION remontent jusqu'à la réponse, et pas seulement
        # dans le journal.
        #
        # Elles y mouraient. Une inférence tuée par manque de mémoire laissait la tâche des
        # carotides INTERNES sans masque ; la chaîne émettait « Carotides INTERNES absentes :
        # le NASCET se mesure sur l'interne », le journal le disait, et la réponse rendue au
        # médecin ne portait AUCUN avertissement. Un NASCET calculé sur la primitive seule
        # arrivait donc comme une mesure ordinaire.
        z_kept = series.z[kept]
        # Les trous du masque sont mesurés par la segmentation et FORMULÉS ici : `segment()`
        # ne connaît ni `kept`, qui situe ces coupes dans la série, ni `z`, qui les situe
        # dans le patient. Il ne pourrait citer que l'indice du volume recadré, que le
        # viewer n'affiche nulle part (cf. `gap_warnings`).
        warnings: list[str] = list(seg.warnings) + totalseg.gap_warnings(
            seg.gaps, spacing[0], z=z_kept, kept=kept)
        for w in warnings:
            logger.warning("Mesure %s : %s", dicom_path, w)

        results: dict[Side, tuple[float, float, float] | None] = {}
        for side in ("right", "left"):
            profile = carotid_measure.diameter_profile(seg.sides[side], spacing)
            d = carotid_measure.pick_diameters(profile, z_kept, floor_mm=2 * spacing[1])
            measurable = (d.d_stenosis and d.d_distal and d.d_bulb
                          and d.d_stenosis < d.d_distal)
            if not measurable:
                msg = " | ".join(d.warnings) if d.warnings else "diamètres non disponibles"
                warnings.append(f"Côté {side_adjective(side)} non mesurable : {msg}")
                results[side] = None
            else:
                results[side] = (float(d.d_stenosis), float(d.d_distal), float(d.d_bulb))
        bundle = None
        if outputs is not None:
            bundle, echec = self._write_bundle(outputs, series, kept, spacing, seg, variant)
            if echec:
                warnings.append(echec)
        return SidesMeasurement(sides=results, warnings=warnings, bundle=bundle)

    def _write_bundle(self, outputs: OutputRequest, series, kept, spacing, seg,
                      variant: str) -> tuple[dict | None, str | None]:
        """Écrit le lot, ou dit pourquoi il ne l'a pas été. Ne lève jamais.

        Un lot manquant n'invalide pas une mesure : les diamètres sont le livrable
        clinique, le rapport est ce qui l'accompagne. Faire échouer l'analyse entière
        parce qu'un PNG n'a pas pu s'écrire retirerait au médecin le chiffre qu'il
        attend. En revanche l'échec est ANNONCÉ — un lot silencieusement absent
        ressemble à une analyse réussie.
        """
        try:
            from analysis_bundle import build
        except ImportError as exc:
            return None, (f"Lot de sorties non écrit : `analysis_bundle` absent de cet "
                          f"environnement ({exc.name}).")
        try:
            # Le volume est reconstruit ICI, après la segmentation, et non gardé pendant :
            # les aperçus en ont besoin, l'inférence non. Le tenir d'un bout à l'autre
            # remettrait 0,7 Go au moment précis où la mémoire culmine.
            manifeste = build(
                outputs.analysis_id,
                {"display_name": outputs.display_name or outputs.patient_id},
                series, kept, series.volume(kept), spacing, seg,
                dest_root=outputs.destination,
                model_label=f"TotalSegmentator ({variant})",
            )
        except Exception as exc:                     # noqa: BLE001 - voir docstring
            logger.exception("Lot de sorties non écrit pour %s", outputs.analysis_id)
            return None, f"Lot de sorties non écrit : {type(exc).__name__} — {exc}"
        logger.info("Lot écrit dans %s (%d fichiers)",
                    manifeste["dir"], len(manifeste["files"]))
        return manifeste, None

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        """Un seul côté. Conservé pour les appelants existants et les tests ; une analyse
        complète passe par `measure_sides`, qui ne paie la lecture qu'une fois."""
        return self.measure_sides(dicom_path, variant).sides[side]
