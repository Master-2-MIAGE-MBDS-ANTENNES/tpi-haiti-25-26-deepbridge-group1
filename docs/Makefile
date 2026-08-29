# Fabrique les PDF de la documentation à partir des .md.
#
# Les .md sont la SOURCE DE VÉRITÉ. Les .tex et les .pdf en sont dérivés et ne sont pas
# versionnés — d'abord parce qu'un artefact committé finit toujours par diverger de sa
# source sans que personne ne le voie, ensuite parce que certains PDF embarquent des
# figures de notebooks, c'est-à-dire des coupes de scanner de patients.
#
#   make                    tous les PDF
#   make pipeline-analyse.pdf   un seul
#   make diagrammes         les PNG et SVG à partir des .puml
#   make clean              efface tout ce qui est dérivé
#
# Prérequis : pandoc, xelatex (TeX Live ou MacTeX), et plantuml pour les diagrammes.
#   brew install pandoc plantuml && brew install --cask mactex-no-gui

# `preambule-deepbridge.tex` est écrit à la main : c'est une source, pas un produit.
PREAMBULE := preambule-deepbridge.tex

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

PDFS := $(addsuffix .pdf,$(DOCUMENTS)) rapport-technique.pdf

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

all: $(DIAGRAMMES_PNG) $(PDFS)

# ── Documents courants ───────────────────────────────────────────────────────

%.tex: %.md $(PREAMBULE)
	pandoc $< $(PANDOC_COMMUN) -V fontsize=10pt \
	  -V title="$(TITRE_$*)" -V author="DeepBridge 25/26" -o $@

# ── Rapport technique : corps de 11pt, A4, et une date en page de garde ───────
#
# Le quadruple antislash de `-V date` n'est pas une coquille : le shell en consomme la
# moitié. Avec deux antislashs, LaTeX reçoit `\\[0.3em]`, ce qui ouvre le mode
# mathématique — la date passe en italique et le « û » de « août » disparaît sans erreur.
DATE_RAPPORT ?= Dataset CHU Nice, export 2020–2021 (acquisitions 2010–2017) \\\\[0.3em] 28 août 2026

rapport-technique.pdf: $(DIAGRAMMES_PNG)

rapport-technique.tex: rapport-technique.md $(PREAMBULE)
	pandoc $< $(PANDOC_COMMUN) -V fontsize=11pt -V papersize=a4 \
	  -V title="\vspace{-1.5cm}\color{deepblue}\bfseries DeepBridge — Rapport technique" \
	  -V author="Mesure de sténose carotidienne (NASCET) à partir d'angioscanners DICOM" \
	  -V date="$(DATE_RAPPORT)" -o $@

# ── Compilation ──────────────────────────────────────────────────────────────
#
# xelatex tourne DEUX fois : la première passe écrit le .aux, la seconde résout les
# références qui en dépendent. Une seule passe laisse des « ?? » à la place des renvois.
%.pdf: %.tex
	xelatex -interaction=nonstopmode $< >/dev/null
	xelatex -interaction=nonstopmode $< >/dev/null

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
# Le préambule est exclu nommément : c'est le seul .tex de ce dossier qui soit une source.
clean:
	rm -f $(filter-out $(PREAMBULE),$(wildcard *.tex))
	rm -f $(wildcard *.pdf)
	rm -f *.aux *.log *.out *.fls *.fdb_latexmk *.toc *.synctex.gz
	rm -f diagrammes/*.png diagrammes/*.svg

aide:
	@echo "make                     tous les PDF"
	@echo "make <document>.pdf      un seul document"
	@echo "make diagrammes          PNG et SVG depuis les .puml"
	@echo "make clean               efface tout le dérivé"
	@echo ""
	@echo "Documents : $(DOCUMENTS) rapport-technique"
