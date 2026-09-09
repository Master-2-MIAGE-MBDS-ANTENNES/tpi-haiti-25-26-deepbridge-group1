"""Relecture d'un DICOM SEG corrigé au navigateur, et remesure sur ce masque.

Le symétrique exact de `analysis_bundle/masks.py:write_dicom_seg`. Celui-ci écrit deux
segments — 1 pour la carotide droite, 2 pour la gauche — une trame par coupe conservée,
dans l'ordre de l'axe z. On relit par la même convention.

**Le rattachement se fait par `SOPInstanceUID`, jamais par l'indice de trame.** Le
navigateur n'envoie que les coupes où le médecin a dessiné : un SEG de 40 trames pour une
série qui en compte 617 est le cas NORMAL, pas une anomalie. Compter les trames pour
retrouver les coupes décalerait le masque sans qu'aucune erreur ne soit levée — et un
masque décalé rend un NASCET plausible, donc invérifiable à l'œil.

Aucune inférence ici : le médecin a déjà tranché ce qui est de la lumière. On mesure ce
qu'il a dessiné, et rien d'autre.
"""

from __future__ import annotations

import io
import logging

import numpy as np

from . import carotid_measure, dicom_volume, neck_bounds, totalseg

logger = logging.getLogger("deepbridge.ml")

SEGMENT_NUMBERS = {"right": 1, "left": 2}


def source_uids(series, kept) -> list[str]:
    """SOPInstanceUID des coupes conservées, dans l'ordre du volume recadré."""
    import pydicom

    return [str(pydicom.dcmread(series.files[i], stop_before_pixels=True).SOPInstanceUID)
            for i in kept]


def segment_numbers(seg) -> dict[str, int]:
    """Numéro de segment par côté, lu DANS le fichier plutôt que supposé.

    Le SEG du lot numérote 1 la droite et 2 la gauche. Celui que produit le navigateur ne
    reprend pas forcément cette numérotation : il n'écrit que les segments non vides, et
    les renumérote. Supposer 1 et 2 faisait échouer la relecture sur « Segment numbers
    array contains invalid values » — et, dans le pire des cas, aurait pu mesurer la
    gauche en croyant lire la droite.

    On se rattache donc au LIBELLÉ, qui est le seul identifiant stable entre les deux
    écrivains, et on retombe sur la numérotation par défaut s'il est absent.
    """
    presents = {int(n) for n in getattr(seg, "segment_numbers", []) or []}
    par_libelle: dict[str, int] = {}
    for numero in presents:
        try:
            libelle = (seg.get_segment_description(numero).segment_label or "").lower()
        except Exception:                                    # noqa: BLE001
            continue
        for side in SEGMENT_NUMBERS:
            if side in libelle:
                par_libelle[side] = numero

    out: dict[str, int] = {}
    for side, defaut in SEGMENT_NUMBERS.items():
        numero = par_libelle.get(side, defaut)
        if numero in presents:
            out[side] = numero
        else:
            logger.warning("Aucun segment pour le côté %s dans la révision "
                           "(segments présents : %s)", side, sorted(presents))
    return out


def masks_from_seg(seg_bytes: bytes, series, kept) -> dict[str, np.ndarray]:
    """Un masque booléen par côté, dans le repère du volume recadré.

    Les coupes que le SEG ne mentionne pas sont vides plutôt qu'absentes : c'est ce que
    veut dire « le médecin n'a rien dessiné ici ».
    """
    import highdicom as hd

    seg = hd.seg.segread(io.BytesIO(seg_bytes))
    uids = source_uids(series, kept)
    vide = np.zeros((len(kept), *series.hu(kept[0]).shape), dtype=bool)
    masks: dict[str, np.ndarray] = {side: vide.copy() for side in SEGMENT_NUMBERS}
    for side, number in segment_numbers(seg).items():
        pixels = seg.get_pixels_by_source_instance(
            source_sop_instance_uids=uids,
            segment_numbers=[number],
            combine_segments=False,
            assert_missing_frames_are_empty=True,
            # Le SEG écrit par le NAVIGATEUR ne déclare pas `SpatialLocationsPreserved`,
            # attribut que highdicom exige avant d'indexer par coupe source. Celui du lot,
            # écrit par highdicom, le déclare — d'où une erreur qui n'apparaît que sur les
            # révisions. Le passer outre est ici justifié et non commode : le masque du
            # navigateur est dessiné SUR les coupes sources, sans rééchantillonnage ni
            # recalage, donc les positions sont préservées par construction. Le
            # rattachement reste fait par SOPInstanceUID, jamais par indice de trame.
            ignore_spatial_locations=True,
        )
        masks[side] = np.asarray(pixels)[..., 0].astype(bool)
    return masks


def measure_masks(masks: dict[str, np.ndarray], spacing, z_kept, kept=None) -> dict[str, dict]:
    """Diamètres et NASCET par côté, sur des masques fournis.

    Un côté que le médecin a laissé vide, ou dont il n'a gardé qu'un fragment, n'est pas
    mesurable : on le dit, on ne le remplace pas par la mesure machine. Recopier
    silencieusement l'ancienne valeur ferait passer une correction pour une confirmation.

    **La règle d'admissibilité est celle de l'analyse**, `analysis_bundle.measurement` :
    un diamètre de sténose au plancher de résolution fait refuser la mesure. Elle manquait
    ici, si bien qu'une révision publiait un NASCET que la chaîne d'analyse aurait tu —
    et le panneau du viewer affiche les deux côte à côte, comme s'ils avaient passé les
    mêmes contrôles. Corriger un masque pouvait ainsi faire APPARAÎTRE un chiffre là où la
    machine s'était tue, ce qui se lit comme un progrès.

    `kept` ne sert qu'aux avertissements : il situe les trous restants dans la série, donc
    dans la numérotation que le viewer affiche. Sans lui la phrase se dénonce comme
    interne (cf. `totalseg.gap_warnings`).
    """
    from domain import stenosis

    out: dict[str, dict] = {}
    for side, mask in masks.items():
        # Les trous SUBSISTANTS, mesurés sur le masque corrigé. C'est le seul retour qui
        # dise si la propagation en z a refermé le décrochage : le worker annonçait
        # jusqu'ici un nombre de coupes écrites, pas un résultat.
        trous = totalseg.gaps(mask) if mask.any() else []
        avertissements = totalseg.gap_warnings({side: trous}, spacing[0],
                                               z=z_kept, kept=kept)

        if not mask.any():
            out[side] = {"measurable": False, "warnings": avertissements,
                         "reason": "aucun voxel dessiné de ce côté dans la révision"}
            continue
        profile = carotid_measure.diameter_profile(mask, spacing)
        d = carotid_measure.pick_diameters(profile, z_kept, floor_mm=2 * spacing[1])
        avertissements += list(d.warnings)
        if not (d.d_stenosis and d.d_distal and d.d_bulb):
            out[side] = {"measurable": False, "warnings": avertissements,
                         "reason": " | ".join(d.warnings) or "diamètres de référence absents"}
            continue
        au_plancher = [w for w in d.warnings if "PLANCHER" in w]
        if au_plancher:
            out[side] = {"measurable": False, "warnings": avertissements,
                         "reason": " | ".join(au_plancher)}
            continue
        assessment = stenosis.assess(float(d.d_stenosis), float(d.d_distal), float(d.d_bulb))
        out[side] = {
            "measurable": True,
            "warnings": avertissements,
            "d_stenosis": float(d.d_stenosis),
            "d_distal": float(d.d_distal),
            "d_bulb": float(d.d_bulb),
            "nascet_percent": assessment.nascet_percent,
            "ecst_percent": assessment.ecst_percent,
            "severity": assessment.severity,
        }
    return out


def measure_revision(dicom_path: str, seg_bytes: bytes) -> dict[str, dict]:
    """Charge la série, refait le MÊME recadrage, et mesure le masque corrigé.

    Le recadrage est déterministe et partagé (`neck_bounds.profile_step`) : il rend les
    mêmes bornes que l'analyse d'origine, donc les deux mesures sont comparables. C'est
    ce qui permet d'afficher un écart plutôt que deux chiffres sans rapport.
    """
    series = dicom_volume.load_series(dicom_path)
    z, air = neck_bounds.air_profile(series)
    bounds = neck_bounds.find_neck(z, air)
    if not bounds.valid:
        raise ValueError("Bornage cervical impossible : " + " | ".join(bounds.warnings))
    kept = neck_bounds.crop_indices(series, bounds)
    spacing = (series.spacing_z, *series.pixel_spacing)
    masks = masks_from_seg(seg_bytes, series, kept)
    return measure_masks(masks, spacing, series.z[kept], kept=kept)
