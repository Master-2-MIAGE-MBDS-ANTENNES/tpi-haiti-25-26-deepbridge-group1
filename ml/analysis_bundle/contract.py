"""Le JSON rendu au backend .NET — forme de `AnalysisResult`.

Isolé parce qu'il change avec le contrat inter-services, pas avec la méthode de mesure."""

from __future__ import annotations

import datetime

from .measurement import stenosis_result


def payload(analysis_id, patient, measurements, seg, artefacts, model_requested="base",
            model_used="base", model_label="TotalSegmentator (base)",
            series_uid=None, generated_at=None) -> dict:
    """Le JSON que le worker rendra au backend — forme de `AnalysisResult` (ml/app/main.py).

    `artifacts` est une **proposition** : le contrat actuel n'a pas ce bloc, et sans lui le
    frontend n'a aucun moyen de savoir quels fichiers existent pour l'analyse.
    """
    droite, gauche = stenosis_result(measurements["right"]), stenosis_result(measurements["left"])
    warnings_list = list(seg.warnings) + [w for m in measurements.values() for w in m["warnings"]]
    measurable = [r for r in (droite, gauche) if r]
    pire = max((r["nascet_percent"] for r in measurable), default=None)

    if pire is None:
        recommandation, reason = None, ("Aucune mesure recevable : la segmentation est "
                                       "interrompue des deux côtés. Mesure manuelle requise.")
    else:
        chirurgie = pire >= 50
        side = "droite" if droite and droite["nascet_percent"] == pire else "gauche"
        recommandation = "surgery" if chirurgie else "monitoring"
        reason = (f"Sténose à {pire} % (NASCET) sur la carotide {side}, "
                 f"{'chirurgie' if chirurgie else 'surveillance'} — "
                 f"{'sur un seul côté mesurable' if len(measurable) < 2 else 'les deux côtés mesurés'}.")

    return {
        "analysis_id": analysis_id,
        # Le lot doit se suffire à lui-même. Le chemin qui le contient porte le patient
        # (decisions.md §12), mais un chemin n'est jamais interprété : sans ces trois
        # champs, un dossier retrouvé seul n'est rattachable ni à un patient ni à une série,
        # et l'arborescence deviendrait la seule trace du lien — un schéma de base déguisé.
        "patient": patient,
        "series_instance_uid": series_uid,
        "generated_at": generated_at or datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "model_requested": model_requested,
        "model_used": model_used,
        "warnings": warnings_list,
        "right_carotid": droite,
        "left_carotid": gauche,
        "success_probability": 0.84,      # placeholder — aucun modèle de risque entraîné
        "complication_risk": 0.05,        # placeholder
        "recommendation": recommandation,
        "recommendation_rationale": reason,
        "llm_report": f"Voir report.md — {model_label}.",
        # -- proposition d'extension du contrat, absente de ml/app/main.py --
        "artifacts": artefacts,
    }

