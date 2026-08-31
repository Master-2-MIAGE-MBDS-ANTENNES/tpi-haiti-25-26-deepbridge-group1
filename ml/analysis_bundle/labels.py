"""Couleurs et libellés de côté, partagés par les aperçus et le rapport."""

from __future__ import annotations

from domain.stenosis import SIDE_LABELS

COLORS = {"right": "tab:cyan", "left": "tab:orange"}
# Reprise du domaine plutôt que recopiée : la même table servait ici et dans les
# avertissements du worker, et seule celle-ci était juste.
LABELS = dict(SIDE_LABELS)
