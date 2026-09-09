# Fabrique les PDF de la documentation à partir des .md.
#
# Les .md sont la SOURCE DE VÉRITÉ. Les .tex et les .pdf en sont dérivés et ne sont pas
# versionnés — d'abord parce qu'un artefact committé finit toujours par diverger de sa
# source sans que personne ne le voie, ensuite parce que certains PDF embarquent des
# figures de notebooks, c'est-à-dire des coupes de scanner de patients.
#
#   make                    tous les PDF, plus le support de soutenance
#   make pipeline-analyse.pdf   un seul
#   make soutenance         le .pptx de soutenance et ses schémas
#   make diagrammes         les PNG et SVG à partir des .puml
#   make clean              efface le dérivé — les deux livrables versionnés sont épargnés
#
# Prérequis : pandoc, xelatex (TeX Live ou MacTeX), et plantuml pour les diagrammes.
#   brew install pandoc plantuml && brew install --cask mactex-no-gui
# Pour le support de soutenance : node avec pptxgenjs, et matplotlib.
#   npm install -g pptxgenjs

# `preambule-deepbridge.tex` est écrit à la main : c'est une source, pas un produit.
PREAMBULE := preambule-deepbridge.tex

# Préambule propre au rapport de soutenance : il passe APRÈS le préambule commun et
# corrige sa présentation — titres noirs numérotés, page de garde, folio en pied. Les
# autres documents ne le reçoivent pas et gardent leur mise en page.
PREAMBULE_RAPPORT := preambule-rapport.tex

# Les deux préambules réunis : `clean` doit les épargner, eux seuls parmi les .tex.
PREAMBULES := $(PREAMBULE) $(PREAMBULE_RAPPORT)

# Bibliographie du rapport technique. Elle n'est passée qu'à ce document : les autres ne
# citent rien, et `--citeproc` sur un document sans citation coûte une passe pour rien.
BIB := deepbridge.bib

# Un document par ligne. Ajouter un document = ajouter son titre ici, rien d'autre.
# Le titre sert de titre de couverture ; il est volontairement plus court que le
# titre H1 du .md, qui peut porter un sous-titre après deux-points.
TITRE_annotation-3d      := Produire des annotations 3D pour entraîner le modèle
TITRE_bifurcation        := Pourquoi la bifurcation carotidienne n'apparaît pas dans les masques
TITRE_continuite-masque  := Rétablir la continuité du masque carotidien
TITRE_contour-actif      := Suivre le vaisseau, puis délimiter la lumière
TITRE_flux-analyse       := Flux d'une analyse de sténose
TITRE_frontend-viewer    := L'écran d'analyse et la visionneuse DICOM
TITRE_pipeline-analyse   := Le pipeline d'analyse
TITRE_reperage-yolo      := Repérer les vaisseaux carotidiens avec YOLO

DOCUMENTS := annotation-3d bifurcation continuite-masque contour-actif \
             flux-analyse frontend-viewer pipeline-analyse reperage-yolo

PDFS := $(addsuffix .pdf,$(DOCUMENTS)) rapport-technique.pdf rapport.pdf

SOUTENANCE := soutenance-deepbridge.pptx

# Les deux livrables versionnés. `clean` les épargne : les effacer salirait l'index de
# quelqu'un qui voulait seulement se débarrasser des fichiers auxiliaires de LaTeX.
LIVRABLES := rapport.pdf $(SOUTENANCE)

# PNG des diagrammes. Le rapport technique les inclut : sans eux, xelatex ne signale
# qu'un avertissement puis échoue sur une division par zéro, à cent lignes de là.
PUML := $(wildcard diagrammes/*.puml)
DIAGRAMMES_PNG := $(PUML:.puml=.png)
DIAGRAMMES_SVG := $(PUML:.puml=.svg)

PANDOC_COMMUN := -s --from=markdown --columns=60 --to=latex \
                 --include-in-header=$(PREAMBULE) \
                 -V documentclass=article -V lang=fr --syntax-highlighting=tango

.PHONY: all diagrammes clean aide
.SECONDARY:                     # garde les .tex intermédiaires pendant la fabrication

all: $(DIAGRAMMES_PNG) $(PDFS) $(SOUTENANCE)

# ── Documents courants ───────────────────────────────────────────────────────

%.tex: %.md $(PREAMBULE)
	pandoc $< $(PANDOC_COMMUN) -V fontsize=10pt \
	  -V title="$(TITRE_$*)" -V author="DeepBridge 25/26" -o $@

# ── Rapport technique : corps de 11pt, A4, et une date en page de garde ───────
#
# Le quadruple antislash de `-V date` n'est pas une coquille : le shell en consomme la
# moitié. Avec deux antislashs, LaTeX reçoit `\\[0.3em]`, ce qui ouvre le mode
# mathématique — la date passe en italique et le « û » de « août » disparaît sans erreur.
DATE_RAPPORT ?= Dataset CHU Nice, export 2020–2021 (acquisitions 2010–2017) \\\\[0.3em] 8 septembre 2026

rapport-technique.pdf: $(DIAGRAMMES_PNG)

rapport-technique.tex: rapport-technique.md $(PREAMBULE) $(BIB)
	pandoc $< $(PANDOC_COMMUN) --citeproc --bibliography=$(BIB) -M lang=fr \
	  -V fontsize=11pt -V papersize=a4 \
	  -V title="\vspace{-1.5cm}\color{deepblue}\bfseries DeepBridge — Rapport technique" \
	  -V author="Mesure de sténose carotidienne (NASCET) à partir d'angioscanners DICOM" \
	  -V date="$(DATE_RAPPORT)" -o $@

# ── Rapport de projet : le livrable de soutenance ────────────────────────────
#
# C'est le SEUL PDF versionné du dossier — `.gitignore` porte l'exception et dit
# pourquoi. Conséquence : `make clean` l'efface comme les autres, et il faut alors le
# reprendre par `git checkout docs/rapport.pdf`. Il embarque deux figures d'imagerie de
# `docs/images/`, versionnées et assumées — voir la section du rapport sur ce choix.
#
# Table des matières : le plan imposé compte cinq parties, un correcteur doit pouvoir y
# naviguer. Profondeur 2 — plus fin allongerait sans servir.
# Établissement, formation, sous-titre et encadrant sont dans $(PREAMBULE_RAPPORT) :
# la page de garde les compose, et une chaîne LaTeX qui traverse make puis le shell se
# paie en antislashs doublés. Ne restent ici que le titre, les auteurs et la date.
#
# Un `-V author` par personne : pandoc en fait une liste, que la page de garde empile.
rapport.tex: rapport.md $(PREAMBULE) $(PREAMBULE_RAPPORT) $(BIB)
	pandoc $< $(PANDOC_COMMUN) --include-in-header=$(PREAMBULE_RAPPORT) \
	  --citeproc --bibliography=$(BIB) -M lang=fr \
	  --number-sections --toc --toc-depth=2 \
	  -V fontsize=11pt -V papersize=a4 \
	  -V title="Conception et Développement de DeepBridge" \
	  -V keywords="sténose carotidienne, NASCET, angioscanner, DICOM, segmentation 3D, apprentissage profond, TotalSegmentator, MedSAM2, imagerie médicale" \
	  -V author="Pierre Robentz Cassion" \
	  -V author="Ismael Romelus" \
	  -V author="Carlory Eliantus" \
	  -V date="8 septembre 2026" -o $@

# ── Compilation ──────────────────────────────────────────────────────────────
#
# xelatex tourne DEUX fois : la première passe écrit le .aux, la seconde résout les
# références qui en dépendent. Une seule passe laisse des « ?? » à la place des renvois.
%.pdf: %.tex
	xelatex -interaction=nonstopmode $< >/dev/null
	xelatex -interaction=nonstopmode $< >/dev/null

# ── Support de soutenance ────────────────────────────────────────────────────
#
# Même partage qu'ailleurs : `build.js` et `figures.py` sont les sources, le .pptx est
# le produit. Il est tout de même versionné — c'est un livrable, et un correcteur ne
# doit pas avoir à installer Node pour l'ouvrir.
#
# matplotlib vit dans l'environnement de `ml/tools` : les schémas y sont dessinés
# plutôt que d'ajouter une dépendance à la documentation.
PYTHON_ML := ../ml/tools/.venv/bin/python3
FIGURES_SOUTENANCE := soutenance/figures/diametres.png soutenance/figures/interruption.png

.PHONY: soutenance
soutenance: $(SOUTENANCE)

$(FIGURES_SOUTENANCE): soutenance/figures.py
	$(PYTHON_ML) soutenance/figures.py

$(SOUTENANCE): soutenance/build.js $(FIGURES_SOUTENANCE)
	NODE_PATH=$$(npm root -g) node soutenance/build.js

# ── Diagrammes ───────────────────────────────────────────────────────────────
#
# PNG pour les documents et les PDF, SVG pour l'affichage web où il se redimensionne.
diagrammes: $(DIAGRAMMES_PNG) $(DIAGRAMMES_SVG)

diagrammes/%.png: diagrammes/%.puml
	plantuml -tpng $<

diagrammes/%.svg: diagrammes/%.puml
	plantuml -tsvg $<

# ── Nettoyage ────────────────────────────────────────────────────────────────
#
# Deux exclusions nommées. Les préambules sont les seuls .tex de ce dossier qui soient
# des sources ; et les deux livrables versionnés survivent, parce qu'effacer un fichier
# suivi par git n'est pas ce qu'on attend d'un `clean`.
clean:
	rm -f $(filter-out $(PREAMBULES),$(wildcard *.tex))
	rm -f $(filter-out $(LIVRABLES),$(wildcard *.pdf))
	rm -f *.aux *.log *.out *.fls *.fdb_latexmk *.toc *.synctex.gz
	rm -f diagrammes/*.png diagrammes/*.svg
	rm -f soutenance/figures/*.png

aide:
	@echo "make                     tous les PDF"
	@echo "make <document>.pdf      un seul document"
	@echo "make soutenance          le .pptx de soutenance"
	@echo "make diagrammes          PNG et SVG depuis les .puml"
	@echo "make clean               efface tout le dérivé"
	@echo ""
	@echo "Documents : $(DOCUMENTS) rapport-technique rapport"
