"use client";

// Le parcours annoncé par le projet : modèle spécialisé → MedSAM2 → correction et
// validation par le médecin. Chaque étape porte son état RÉEL. Une étape qu'aucun
// service n'expose est affichée comme indisponible, pas comme un bouton inerte.

import { useEffect, useState } from "react";
import { utilities as csUtilities } from "@cornerstonejs/core";
import { api } from "@/services/api";
import type { AnalysisResponse, DatasetSeries } from "@/services/api";
import type { PrimaryTool, OutilMpr } from "@/lib/cornerstone/init";

type EtatEtape = "fait" | "reserve" | "indisponible" | "manuel";

const PASTILLE: Record<EtatEtape, string> = {
  fait:         "bg-emerald-500",
  reserve:      "bg-amber-500",
  indisponible: "bg-slate-600",
  manuel:       "bg-sky-500",
};

export function WorkflowPanel({
  analyse, outil, onOutil, segmentationChargee, mpr, outilMpr, onOutilMpr,
  patientId, serieAffichee, lancement, onLancer, invite, onInvite, onPropager,
  segmentActif,
}: {
  analyse: AnalysisResponse | null;
  outil: PrimaryTool;
  onOutil: (o: PrimaryTool) => void;
  segmentationChargee: boolean;
  /** Dossier auquel rattacher une analyse lancée d'ici. `null` = pas de dossier. */
  patientId: string | null;
  serieAffichee: DatasetSeries | null;
  lancement:
    | { phase: "repos" }
    | { phase: "envoi" }
    | { phase: "suivi"; secondes: number }
    | { phase: "erreur"; message: string };
  onLancer: () => void;
  /** En MPR le bouton gauche pilote le curseur en croix ou la croissance de région ;
   *  le pinceau, lui, travaille sur la pile et reste en vue axiale. */
  mpr: boolean;
  outilMpr: OutilMpr;
  onOutilMpr: (o: OutilMpr) => void;
  /** L'invite MedSAM2 : son état, et de quoi la piloter. */
  invite: {
    actif: boolean;
    phase: "repos" | "envoi" | "propagation" | "erreur";
    message?: string;
    dernier?: { ecrits: number; coupes?: number; ignorees?: number;
                 conflits?: number; autreSegment?: number; annuler: () => void };
    /** Le dernier clic réussi. Sans lui il n'y a rien à propager. */
    clic?: { sop_instance_uid: string; x: number; y: number };
  };
  onInvite: (actif: boolean) => void;
  onPropager: (direction: "forward" | "backward", coupes: number) => void;
  /** Le segment qui recevra l'écriture. Affiché ICI, et pas seulement dans le panneau
   *  Segmentations : c'est d'ici qu'on propage, et le défaut est la carotide droite. */
  segmentActif: { index: number; label: string } | null;
}) {
  const aDesReserves = (analyse?.warnings?.length ?? 0) > 0;
  // L'invite écrit dans le masque de la PILE, comme le pinceau : même contrainte, mêmes
  // deux conditions — un masque chargé, et la vue axiale.
  const inviteUtilisable = segmentationChargee && !mpr;

  const etat1: EtatEtape = !analyse ? "indisponible" : aDesReserves ? "reserve" : "fait";
  // Le serveur de fixtures ne possède qu'un seul lot : une analyse lancée depuis une
  // autre série renvoie quand même celui-là. Le dire, plutôt que de laisser croire
  // que le masque affiché correspond à l'image affichée.
  const desaccordSerie = Boolean(
    analyse?.source_series_uid
    && serieAffichee?.series_instance_uid
    && analyse.source_series_uid !== serieAffichee.series_instance_uid,
  );
  // Deux outils, deux modes : le pinceau écrit dans le masque de la PILE et vit en
  // vue axiale ; la croissance de région travaille sur le VOLUME et n'existe donc
  // qu'en MPR. Aucun des deux ne peut rien sans masque chargé.
  // Sonde au chargement : un bouton qui échoue à tous les coups ne vaut pas mieux
  // qu'aucun bouton. On affiche l'état réel, motif compris.
  const [medsam, setMedsam] = useState<{ available: boolean; reason: string }>({
    available: false, reason: "Vérification du service…",
  });
  useEffect(() => {
    let vivant = true;
    api.getSegmentStatus()
      .then((r) => { if (vivant) setMedsam(r); })
      .catch(() => {
        if (vivant) setMedsam({ available: false, reason: "Service de segmentation interactive injoignable." });
      });
    return () => { vivant = false; };
  }, []);

  const retoucheManuelle = segmentationChargee && !mpr;
  const croissancePossible = segmentationChargee && mpr;
  const etat3: EtatEtape = (retoucheManuelle || croissancePossible) ? "manuel" : "indisponible";

  return (
    <section className="p-4 space-y-4">
      <h2 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
        Parcours
      </h2>

      {/* ① Modèle spécialisé */}
      <Etape n={1} titre="Modèle spécialisé" etat={etat1}>
        {analyse ? (
          <>
            <p>
              Modèle utilisé :{" "}
              <span className="font-mono text-slate-300">{analyse.model_variant}</span>
            </p>
            {aDesReserves && (
              <ul className="mt-1.5 space-y-1">
                {analyse.warnings?.map((w, i) => (
                  <li key={i} className="text-amber-500/90 leading-snug">{w}</li>
                ))}
              </ul>
            )}
            {desaccordSerie && (
              <p className="mt-2 text-amber-500/90 leading-snug">
                L&apos;analyse porte sur une <strong>autre série</strong> que celle
                affichée — c&apos;est le cas du serveur de fixtures, qui ne possède
                qu&apos;un seul lot.
              </p>
            )}
          </>
        ) : (
          <p>Aucune analyse liée à cette vue.</p>
        )}

        {/* Lancer l'analyse sans quitter le viewer. */}
        {lancement.phase === "suivi" || lancement.phase === "envoi" ? (
          <p className="mt-2 flex items-center gap-2 text-slate-400">
            <span className="w-3 h-3 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
            {lancement.phase === "envoi"
              ? "Envoi de la demande…"
              : `Analyse en cours — ${lancement.secondes} s`}
          </p>
        ) : (
          <>
            <button
              onClick={onLancer}
              disabled={!patientId || !serieAffichee}
              title={patientId ? undefined : "Ouvrir le viewer depuis un dossier patient"}
              className="mt-2 w-full px-3 py-1.5 text-[11px] font-medium rounded-md bg-sky-600 text-white hover:enabled:bg-sky-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              {analyse ? "Relancer sur la série affichée" : "Analyser cette série"}
            </button>
            {!patientId && (
              <p className="mt-1.5 text-slate-500 leading-snug">
                Aucun dossier patient : une analyse doit s&apos;y rattacher. Ouvrir le
                viewer depuis un dossier, ou ajouter <code>?patient=…</code> à l&apos;URL.
              </p>
            )}
            {lancement.phase === "erreur" && (
              <p className="mt-1.5 text-red-400 leading-snug">{lancement.message}</p>
            )}
          </>
        )}
      </Etape>

      {/* ② MedSAM2 */}
      <Etape n={2} titre="MedSAM2" etat={medsam.available ? "manuel" : "indisponible"}>
        <p className="leading-relaxed">
          Reprise du masque par un modèle interactif, guidé par des points ou une boîte
          tracés sur la coupe. Le worker expose <code>POST /segment/prompt</code> ;
          l&apos;image y passe par référence et le masque rendu ne concerne qu&apos;une
          coupe, SAM et ses dérivés travaillant coupe par coupe.
        </p>
        <p className={`mt-1.5 leading-snug ${medsam.available ? "text-emerald-400" : "text-slate-500"}`}>
          {/* Le motif vient du worker : « poids absents », « paquet absent »,
              « injoignable »… Un « indisponible » nu enverrait chercher. */}
          {medsam.reason}
        </p>

        {medsam.available && (
          <div className="mt-2.5">
            <button
              onClick={() => onInvite(!invite.actif)}
              disabled={!inviteUtilisable || invite.phase === "envoi"}
              title={inviteUtilisable ? undefined
                : !segmentationChargee ? "Charger d'abord la segmentation"
                : "L'invite écrit dans le masque de la pile : repasser en vue axiale"}
              className={`w-full px-2 py-1.5 text-[11px] rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
                invite.actif && inviteUtilisable
                  ? "bg-sky-600 text-white"
                  : "bg-slate-800 text-slate-300 hover:enabled:bg-slate-700"
              }`}
            >
              {invite.phase === "envoi" ? "Segmentation en cours…"
                : invite.phase === "propagation" ? "Propagation en cours…"
                : invite.actif ? "Clic actif — cliquer dans la lumière"
                : "Segmenter au clic"}
            </button>

            {!inviteUtilisable && (
              <p className="mt-1 text-[11px] text-amber-600/80 leading-snug">
                {!segmentationChargee
                  ? "Charger la segmentation pour l'activer — panneau Segmentations, au-dessus."
                  : "L'invite écrit dans le masque de la pile : repasser en vue axiale."}
              </p>
            )}

            {invite.actif && inviteUtilisable && invite.phase !== "erreur" && (
              <>
                <p className="mt-1 text-[11px] text-slate-500 leading-snug">
                  Un clic dans la lumière du vaisseau, sur la coupe affichée. Le masque
                  s&apos;écrit dans le segment actif — comptez une dizaine de secondes au
                  premier clic, le temps que le modèle se charge.
                </p>
                {/* AVANT le premier clic, et pas seulement au moment de propager : ce
                    premier clic écrit déjà. C'est lui qui, le 09/09, a commencé à
                    relabelliser la carotide gauche en droite sans que rien ne le dise. */}
                <p className="mt-1 text-[11px] leading-snug">
                  <span className="text-slate-500">Écrit dans :</span>{" "}
                  {segmentActif
                    ? <span className="text-slate-200 font-medium">{segmentActif.label}</span>
                    : <span className="text-amber-500">
                        aucun segment actif — choisir le côté dans le panneau Segmentations
                      </span>}
                </p>
              </>
            )}

            {invite.phase === "erreur" && invite.message && (
              <p className="mt-1 text-[11px] text-amber-500 leading-snug">{invite.message}</p>
            )}

            {invite.dernier && invite.phase === "repos" && (
              <div className="mt-1.5 flex items-center gap-2">
                <span className="text-[11px] text-emerald-400">
                  {invite.dernier.ecrits} pixels ajoutés
                  {invite.dernier.coupes !== undefined && ` sur ${invite.dernier.coupes} coupes`}
                </span>
                <button
                  onClick={invite.dernier.annuler}
                  className="px-2 py-0.5 text-[11px] rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors"
                >
                  {invite.dernier.coupes === undefined ? "Annuler ce clic" : "Tout annuler"}
                </button>
              </div>
            )}

            {/* Les voxels tombés sur l'AUTRE carotide. Ils ne sont jamais écrasés — les
                deux carotides ne se recouvrent pas — donc quelques-uns ne sont qu'un
                débordement de frontière. En nombre, ils disent tout autre chose : que le
                masque rendu est celui du côté opposé au segment actif. */}
            {invite.phase === "repos" && (invite.dernier?.conflits ?? 0) > 0 && (
              <p className="mt-1 text-[11px] text-amber-500 leading-snug">
                {invite.dernier?.conflits} pixels non écrits : ils appartiennent déjà à
                l&apos;autre carotide (segment {invite.dernier?.autreSegment}). Un
                débordement de frontière en produit quelques-uns ; s&apos;il y en a
                beaucoup, c&apos;est le segment actif qu&apos;il faut changer.
              </p>
            )}

            {/* Les coupes rendues par le modèle mais hors du masque de travail. Le taire
                laisserait croire que la propagation a couvert toute la plage demandée. */}
            {invite.phase === "repos" && (invite.dernier?.ignorees ?? 0) > 0 && (
              <p className="mt-1 text-[11px] text-amber-600/80 leading-snug">
                {invite.dernier?.ignorees} coupes segmentées mais non écrites : la
                segmentation chargée ne les référence pas.
              </p>
            )}

            {invite.clic && inviteUtilisable && (
              <PropagationZ
                occupe={invite.phase === "envoi" || invite.phase === "propagation"}
                onPropager={onPropager}
              />
            )}
          </div>
        )}
      </Etape>

      {/* ③ Correction et validation */}
      <Etape n={3} titre="Correction et validation" etat={etat3}>
        <p className="leading-relaxed mb-2">
          Retoucher le masque sur la coupe affichée, puis l&apos;enregistrer depuis le
          panneau <em>Segmentations</em> : la correction est déposée comme une révision
          de plus — le masque machine est conservé — et la mesure est refaite dessus.
        </p>

        {/* Aide à la correction : croissance de région, en MPR. */}
        <p className="text-slate-500 mb-1">Assistée — vue MPR</p>
        <button
          onClick={() => onOutilMpr(outilMpr === "region" ? "croix" : "region")}
          disabled={!croissancePossible}
          title={croissancePossible ? undefined
            : !segmentationChargee ? "Charger d'abord la segmentation"
            : "Passer en MPR : la croissance travaille sur le volume"}
          className={`w-full px-2 py-1.5 text-[11px] rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
            outilMpr === "region" && croissancePossible
              ? "bg-sky-600 text-white"
              : "bg-slate-800 text-slate-300 hover:enabled:bg-slate-700"
          }`}
        >
          Croissance de région
        </button>
        {!croissancePossible && (
          <p className="mt-1 text-[11px] text-amber-600/80 leading-snug">
            {!segmentationChargee
              ? "Charger la segmentation pour l'activer — panneau Segmentations, au-dessus."
              : "Passer en vue MPR : la croissance de région travaille sur le volume."}
          </p>
        )}
        <p className="mt-1 mb-3 text-[11px] text-slate-500 leading-snug">
          Un clic dans la lumière ; l&apos;algorithme suit le contraste et s&apos;arrête
          à la paroi. Ce n&apos;est <strong>pas</strong> MedSAM2 — c&apos;est un algorithme
          classique, sans modèle appris, qui marche bien sur un vaisseau opacifié.
        </p>

        <p className="text-slate-500 mb-1">Manuelle — vue axiale</p>
        <div className="flex gap-1">
          {(["brush", "eraser"] as const).map((o) => (
            <button
              key={o}
              onClick={() => onOutil(o)}
              disabled={!retoucheManuelle}
              title={retoucheManuelle ? undefined
                : !segmentationChargee ? "Charger d'abord la segmentation"
                : "Le pinceau écrit dans le masque de la pile : repasser en vue axiale"}
              className={`flex-1 px-2 py-1.5 text-[11px] rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
                // Pendant l'invite, le bouton gauche ne leur appartient plus : le dire.
                outil === o && !invite.actif
                  ? "bg-sky-600 text-white" : "bg-slate-800 text-slate-300 hover:enabled:bg-slate-700"
              }`}
            >
              {o === "brush" ? "Pinceau" : "Gomme"}
            </button>
          ))}
          <button
            onClick={annuler}
            disabled={!retoucheManuelle}
            className="flex-1 px-2 py-1.5 text-[11px] rounded-md bg-slate-800 text-slate-300 hover:enabled:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            Annuler
          </button>
        </div>
        {/* Le MASQUE d'abord, la vue ensuite. L'ordre inverse envoyait changer de vue
            alors que la segmentation n'était pas chargée — un conseil qui n'y changeait
            rien, et plus déroutant qu'un bouton grisé sans explication. */}
        {!retoucheManuelle && (
          <p className="mt-1.5 text-[11px] text-amber-600/80 leading-snug">
            {!segmentationChargee
              ? "Charger la segmentation pour l'activer — panneau Segmentations, au-dessus."
              : "Le pinceau écrit dans le masque de la pile : repasser en vue axiale."}
          </p>
        )}
        {retoucheManuelle && (
          <p className="mt-1.5 text-[11px] text-slate-500 leading-snug">
            Choisir d&apos;abord le segment à modifier dans le panneau <em>Segmentations</em> :
            sans segment actif, le pinceau n&apos;écrit nulle part.
          </p>
        )}
      </Etape>
    </section>
  );
}

/** Étendre le clic aux coupes voisines, dans un sens ou dans l'autre.
 *
 *  N'apparaît qu'APRÈS un clic réussi : c'est ce clic qui est rejoué, et le proposer
 *  avant laisserait un bouton sans rien à propager.
 *
 *  Le sens est celui du défilement des coupes, pas une orientation anatomique — le
 *  décrochage se trouve d'un côté ou de l'autre de la coupe où le médecin est, et c'est
 *  la seule chose qu'il ait besoin de désigner.
 */
function PropagationZ({ occupe, onPropager }: {
  occupe: boolean;
  onPropager: (direction: "forward" | "backward", coupes: number) => void;
}) {
  // 16 par défaut : le décrochage relevé sur le corpus fait 17 coupes d'un côté et 14 de
  // l'autre. Le worker plafonne à 32, et refuse au-delà.
  const [coupes, setCoupes] = useState(16);

  return (
    <div className="mt-2 pt-2 border-t border-slate-800">
      <p className="text-[11px] text-slate-400 leading-snug">
        Étendre ce clic aux coupes voisines. Le modèle garde une mémoire d&apos;une coupe
        à l&apos;autre — comptez une seconde par coupe, davantage si le worker est
        chargé.
      </p>
      <div className="mt-1.5 flex items-center gap-1.5">
        <button
          onClick={() => onPropager("backward", coupes)}
          disabled={occupe}
          className="flex-1 px-2 py-1 text-[11px] rounded-md bg-slate-800 text-slate-300 hover:enabled:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          ↑ Coupes précédentes
        </button>
        <select
          value={coupes}
          onChange={(e) => setCoupes(Number(e.target.value))}
          disabled={occupe}
          aria-label="Nombre de coupes à propager"
          className="px-1.5 py-1 text-[11px] rounded-md bg-slate-800 text-slate-300 disabled:opacity-40"
        >
          {[4, 8, 16, 24, 32].map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        <button
          onClick={() => onPropager("forward", coupes)}
          disabled={occupe}
          className="flex-1 px-2 py-1 text-[11px] rounded-md bg-slate-800 text-slate-300 hover:enabled:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          Coupes suivantes ↓
        </button>
      </div>
    </div>
  );
}

/** Annule le dernier coup de pinceau ou de gomme. Cornerstone empile les
 *  modifications de labelmap dans son historique par défaut. */
function annuler() {
  csUtilities.HistoryMemo.DefaultHistoryMemo.undo();
}

function Etape({ n, titre, etat, children }: {
  n: number; titre: string; etat: EtatEtape; children: React.ReactNode;
}) {
  const libelle = {
    fait: "terminée", reserve: "avec réserves",
    indisponible: "non disponible", manuel: "à la main",
  }[etat];

  return (
    <div className={`rounded-lg border p-3 ${
      etat === "indisponible" ? "border-slate-800 bg-slate-900/50" : "border-slate-700 bg-slate-800/40"
    }`}>
      <div className="flex items-center gap-2 mb-1.5">
        <span className={`w-2 h-2 rounded-full shrink-0 ${PASTILLE[etat]}`} />
        <span className="text-xs font-medium text-slate-200">{n}. {titre}</span>
        <span className="ml-auto text-[10px] text-slate-500">{libelle}</span>
      </div>
      <div className="text-[11px] text-slate-400 pl-4">{children}</div>
    </div>
  );
}
