"""Adaptateur MedSAM2 — segmentation interactive d'UNE coupe, guidée par des points.

MedSAM2 ne tient pas `Segmenter`, dont le contrat porte sur un volume
(docs/annotation-3d.md) : il travaille coupe par coupe. Ni `Trainer` : on l'utilise tel
quel, pour la correction humaine qui produira les étiquettes manquantes.

Il ne mesure aucun diamètre et ne remplace pas TotalSegmentator.
"""

from __future__ import annotations

import gc
import logging
import os
import threading
from typing import Any

import numpy as np

logger = logging.getLogger("deepbridge.ml")

# La configuration DOIT correspondre au checkpoint. Celui que `ml-weights` dépose est un
# state_dict SAM2 nu — 471 tenseurs, 38,96 M paramètres, `patch_embed` à 96 canaux,
# 12 blocs de tronc : SAM2.1 hiera_tiny, en résolution 512. Une autre configuration ne
# chargerait pas, ou pire, chargerait partiellement.
MODEL_CONFIG = "configs/sam2.1_hiera_t512.yaml"

# Normalisation ImageNet, reprise telle quelle de `sam2.utils.misc.load_video_frames`.
# Les valeurs sont recopiées et non importées : elles y sont des valeurs par défaut
# d'arguments, donc pas une constante publique sur laquelle s'appuyer.
FRAME_MEAN = (0.485, 0.456, 0.406)
FRAME_STD = (0.229, 0.224, 0.225)


class MedSAM2:
    """Disponibilité des poids ET du prédicteur, puis l'inférence de coupe."""

    name = "medsam2"

    def __init__(self, weights: str) -> None:
        self.weights = weights
        self._predictor: Any = None
        # Le chargement prend plusieurs secondes. Deux invites simultanées le
        # déclencheraient deux fois et doubleraient la pointe mémoire, dans un conteneur
        # qui bute déjà sur TotalSegmentator.
        self._lock = threading.Lock()

    # ── port Availability ──

    def predictor_ready(self) -> tuple[bool, str]:
        """Le code d'inférence est-il là ? Les poids seuls ne rendent rien utilisable.

        Ce contrôle existe parce que la seule présence du fichier de poids faisait passer
        l'étape 2 du viewer au vert pendant que chaque clic du médecin retombait sur un
        501 : une capacité annoncée que le système n'avait pas.
        """
        try:
            import sam2  # noqa: F401
        except ImportError:
            return False, ("Poids présents mais paquet `sam2` absent de l'environnement "
                           "du worker : voir MedSAM2 dans ml/requirements.txt")
        return True, "prédicteur branché"

    def available(self) -> tuple[bool, str]:
        if not os.path.isfile(self.weights):
            return False, f"Poids absents : {self.weights}"
        pret, motif = self.predictor_ready()
        if not pret:
            return False, motif
        return True, f"MedSAM2 prêt ({self.weights})"

    # ── inférence ──

    def _load(self) -> Any:
        """Construit le prédicteur, une seule fois, et le garde.

        RÉSIDENT plutôt que rechargé à chaque appel : hiera_tiny pèse 156 Mo, et le
        médecin clique plusieurs fois de suite sur la même coupe pour affiner. Recharger
        à chaque invite ajouterait plusieurs secondes à chaque clic pour économiser une
        mémoire qui reste modeste devant celle de TotalSegmentator.
        """
        if self._predictor is not None:
            return self._predictor
        with self._lock:
            if self._predictor is not None:                 # posé pendant l'attente
                return self._predictor
            from sam2.build_sam import build_sam2
            from sam2.sam2_image_predictor import SAM2ImagePredictor

            logger.info("MedSAM2 : chargement de %s (%s)", self.weights, MODEL_CONFIG)
            modele = build_sam2(MODEL_CONFIG, self.weights, device="cpu")
            self._predictor = SAM2ImagePredictor(modele)
            logger.info("MedSAM2 : prédicteur prêt")
        return self._predictor

    def segment_slice(self, image: np.ndarray,
                      points: list[tuple[int, int, int]] | None = None,
                      box: list[int] | None = None) -> np.ndarray:
        """Masque booléen d'UNE coupe, guidé par des points et/ou une boîte.

        `image` est en niveaux de gris 8 bits ; `points` vaut [(x, y, label), ...] avec
        label 1 pour « dedans » et 0 pour « dehors ». `box` vaut [x0, y0, x1, y1].

        Rend le masque au format de l'image d'entrée. `multimask_output=False` : le
        contrat ne porte qu'un masque, et laisser le modèle en proposer trois obligerait
        à choisir ici, sans le médecin.
        """
        if not points and box is None:
            raise ValueError("Invite vide : au moins un point ou une boîte est nécessaire")

        predictor = self._load()
        # SAM2 attend trois canaux : la coupe est en niveaux de gris, on la réplique.
        rgb = np.repeat(np.asarray(image, dtype=np.uint8)[:, :, None], 3, axis=2)
        predictor.set_image(rgb)

        coords = np.array([[p[0], p[1]] for p in points], dtype=np.float32) if points else None
        labels = np.array([p[2] for p in points], dtype=np.int32) if points else None

        masks, scores, _ = predictor.predict(
            point_coords=coords,
            point_labels=labels,
            box=np.array(box, dtype=np.float32) if box is not None else None,
            multimask_output=False,
        )
        logger.info("MedSAM2 : masque rendu, score %.3f", float(np.ravel(scores)[0]))
        return np.asarray(masks[0], dtype=bool)

    # ── propagation en z ──

    def _build_video_predictor(self) -> Any:
        """Construit le prédicteur vidéo, et ne le garde PAS.

        Choix inverse de celui du prédicteur d'image (`_load`), et pour une raison
        opposée : la propagation est rare et dure une minute, si bien que les secondes de
        chargement se noient dedans, tandis que son état d'inférence — les images
        prétraitées, la mémoire inter-coupes — est ce qui pèse. Dans un conteneur de 8 Go
        où l'analyse a été mesurée à 7,65, ce qui est rare doit rendre sa mémoire.

        Le prédicteur d'image, lui, sert des clics de 1,8 s enchaînés sur la même coupe :
        le recharger à chaque fois se verrait à l'écran.
        """
        from sam2.build_sam import build_sam2_video_predictor_npz

        logger.info("MedSAM2 : chargement du prédicteur vidéo (%s)", MODEL_CONFIG)
        return build_sam2_video_predictor_npz(MODEL_CONFIG, self.weights, device="cpu")

    @staticmethod
    def _as_frames(images: list[np.ndarray], image_size: int) -> Any:
        """Pile de coupes 8 bits -> le tenseur que `init_state` attend.

        `init_state` reçoit la pile déjà prête : la variante NPZ a mis de côté le
        `load_video_frames` de SAM2, qui lisait un dossier de JPEG. Le prétraitement
        qu'elle faisait doit donc être refait ICI, et à l'identique — mise à l'échelle du
        modèle, division par 255, puis normalisation ImageNet. Une normalisation
        différente ne lève aucune erreur : elle dégrade le masque en silence.
        """
        import torch

        stack = np.stack([np.asarray(im, dtype=np.uint8) for im in images])
        frames = torch.from_numpy(stack).float().div_(255.0)          # [N, H, W]
        frames = frames.unsqueeze(1).expand(-1, 3, -1, -1)            # niveaux de gris -> RVB
        if frames.shape[-2:] != (image_size, image_size):
            frames = torch.nn.functional.interpolate(
                frames, size=(image_size, image_size), mode="bilinear", align_corners=False)
        mean = torch.tensor(FRAME_MEAN, dtype=torch.float32)[:, None, None]
        std = torch.tensor(FRAME_STD, dtype=torch.float32)[:, None, None]
        return (frames.contiguous() - mean) / std

    def propagate_slices(self, images: list[np.ndarray], prompt_index: int,
                         points: list[tuple[int, int, int]] | None = None,
                         box: list[int] | None = None,
                         backward: bool = False) -> list[np.ndarray | None]:
        """Une invite sur UNE coupe, un masque sur TOUTE la pile.

        Rend une liste alignée sur `images`, un masque booléen par coupe atteinte et
        `None` pour les autres. `prompt_index` désigne la coupe où le médecin a cliqué ;
        `backward` propage vers les indices décroissants de la série.

        C'est `propagate_in_video` qui travaille, et non une boucle d'invites coupe par
        coupe : le prédicteur vidéo garde une mémoire d'une coupe à l'autre, là où des
        invites indépendantes repartent de zéro à chaque fois. Mesuré sur l'interruption
        gauche de l'analyse 790b617c — un seul clic contre quatorze, plus grand saut
        d'aire 14 px contre 17, décroissance monotone sans exception. Écrire la
        propagation à la main aurait produit moins bien, pour plus de travail.

        Les deux `offload` sont demandés, et les mesures ci-dessous sont avec eux : sur
        l'analyse 790b617c, 17 coupes en 14,4 s et 33 — le plafond — en 28,7 s, pour une
        pointe du conteneur à 2,04 Go contre 1,18 au repos.
        """
        if not points and box is None:
            raise ValueError("Invite vide : au moins un point ou une boîte est nécessaire")
        if not 0 <= prompt_index < len(images):
            raise ValueError(
                f"Coupe d'invite hors de la fenêtre : {prompt_index} sur {len(images)}")

        predictor = self._build_video_predictor()
        rows, columns = images[0].shape
        state = predictor.init_state(
            self._as_frames(images, predictor.image_size),
            video_height=rows, video_width=columns,
            offload_video_to_cpu=True, offload_state_to_cpu=True,
        )
        try:
            # Les points sont en coordonnées de la COUPE : `normalize_coords=True` les
            # ramène lui-même à l'échelle interne du modèle, à partir des dimensions
            # passées à `init_state`. Les redimensionner ici les décalerait deux fois.
            coords = np.array([[p[0], p[1]] for p in points],
                              dtype=np.float32) if points else None
            labels = np.array([p[2] for p in points], dtype=np.int32) if points else None
            predictor.add_new_points_or_box(
                state, frame_idx=prompt_index, obj_id=1,
                points=coords, labels=labels,
                box=np.array(box, dtype=np.float32) if box is not None else None,
            )

            masks: list[np.ndarray | None] = [None] * len(images)
            # `max_frame_num_to_track` BORNE la propagation. Sans elle, une invite
            # partirait sur les 1 230 coupes de la série au lieu des dix-sept de
            # l'interruption — la fenêtre est déjà bornée, ceci en est la ceinture.
            for frame, _objects, logits in predictor.propagate_in_video(
                    state, start_frame_idx=prompt_index,
                    max_frame_num_to_track=len(images), reverse=backward):
                # Des logits, pas des probabilités : le seuil est 0.
                masks[frame] = (logits[0, 0] > 0).cpu().numpy().astype(bool)
        finally:
            # L'état porte la pile prétraitée ET la mémoire inter-coupes : c'est lui qui
            # tient le gigaoctet. Le rendre ici, et non au prochain passage du ramasse-
            # miettes, est ce qui permet à une analyse de démarrer juste après.
            predictor.reset_state(state)
            del state, predictor
            gc.collect()

        atteintes = sum(m is not None for m in masks)
        logger.info("MedSAM2 : propagation sur %d coupes (%s), %d masques",
                    len(images), "arrière" if backward else "avant", atteintes)
        return masks
