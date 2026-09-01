FROM python:3.11-slim

WORKDIR /app

# Les poids de TotalSegmentator vivent sur le VOLUME, pas dans l'image (docs/decisions.md
# §11) : le code et les poids n'ont pas le même cycle de vie, et un build qui télécharge
# cesse d'être reproductible. Le service `ml-weights` du compose les y dépose.
# `PIP_DEFAULT_TIMEOUT` et `PIP_RETRIES` ne sont pas du confort. Le défaut de pip est de
# 15 s, et il ne tient pas ici : les roues de cette image se comptent en centaines de
# mégaoctets, la liaison observée le 1er septembre plafonne à ~1,3 Mo/s, et un creux de
# quinze secondes au milieu d'un transfert de 400 Mo fait tomber toute la construction sur
# un ReadTimeoutError. Mesuré : mort à 629 s sur files.pythonhosted.org, sans que rien ne
# soit en cause côté paquets.
#
# Dix tentatives avec le recul progressif de pip, plutôt qu'une seule : ce qu'on rattrape
# ainsi, c'est la coupure passagère, pas le paquet absent — celui-là échoue dix fois et la
# construction s'arrête, ce qui est le comportement voulu.
ENV TOTALSEG_HOME_DIR=/data/models/totalsegmentator \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

# torch AVANT le reste, et depuis l'index CPU : la roue par défaut embarque CUDA, soit
# plusieurs gigaoctets qui ne serviront jamais sur cette cible. `--index-url` et non
# `--extra-index-url` — cet index n'héberge pas fastapi, il ne doit servir qu'à cette ligne.
# torch ET torchvision ENSEMBLE, depuis le même index : TotalSegmentator tire
# torchvision, et pip le prenait alors sur PyPI — une roue construite contre un autre
# torch. `import torchvision` levait « operator torchvision::nms does not exist », et
# TOUTE inférence en conteneur échouait. Le défaut est resté invisible tant que
# `/data/derived` était en lecture seule : le worker ne servait que des masques
# pré-calculés par l'outillage de l'hôte, et ne segmentait jamais lui-même.
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Dépendances d'abord : cette couche est mise en cache tant que requirements.txt ne change pas
COPY requirements.txt .
# `SAM2_BUILD_CUDA=0` : le `setup.py` de SAM2, dont MedSAM2 hérite, tente de compiler une
# extension CUDA. Cette cible est CPU — il n'y a ni nvcc ni carte — et la compilation
# échouerait ou produirait une extension inutilisable. `ALLOW_ERRORS` couvre le cas où
# une autre extension facultative refuserait de se construire : l'inférence par points
# n'en dépend pas.
#
# MedSAM2 est installé À PART, et SANS ISOLATION DE BUILD. La raison est mesurée, deux
# fois, le 1er septembre : son `pyproject.toml` déclare `torch>=2.5.1` en dépendance de
# CONSTRUCTION, et l'isolation de pip lui monte un environnement neuf où elle résout ce
# torch depuis PyPI — donc la variante CUDA. L'index CPU de la ligne ci-dessus ne s'y
# applique pas : il vaut pour l'environnement d'exécution, pas pour celui du build.
#
# Ce que pip télécharge alors, pour exécuter un `setup.py` puis tout jeter :
# torch 427 Mo, cudnn 445 Mo, cusparselt 221 Mo, nccl 206 Mo, cublas 543 Mo, et le reste
# — plus de 2 Go, ~25 min sur une liaison ordinaire. Les deux tentatives sont mortes en
# route sur un `ReadTimeoutError` de files.pythonhosted.org, à 1 414 s et à 1 230 s.
# Sept gros transferts enchaînés : l'échec n'est pas un accident, c'est l'issue probable.
#
# `--no-build-isolation` fait construire MedSAM2 dans l'environnement courant, où torch
# 2.13.0+cpu et setuptools 79 sont DÉJÀ là, posés par les deux étapes précédentes. Les
# deux gigaoctets disparaissent, et avec eux la fenêtre de coupure.
#
# L'épingle reste dans requirements.txt et n'est pas recopiée ici : deux endroits, et le
# commit installé cesserait un jour de correspondre à celui qui est documenté.
RUN grep -v '^MedSAM2 @' requirements.txt > /tmp/requirements-hors-medsam2.txt && \
    SAM2_BUILD_CUDA=0 SAM2_BUILD_ALLOW_ERRORS=1 \
        pip install --no-cache-dir -r /tmp/requirements-hors-medsam2.txt && \
    SAM2_BUILD_CUDA=0 SAM2_BUILD_ALLOW_ERRORS=1 \
        pip install --no-cache-dir --no-build-isolation "$(grep '^MedSAM2 @' requirements.txt)"

# `domain/` et `measurement/` accompagnent `app/` : le worker importe
# `from domain import stenosis`, `from models import ...`, `from measurement import ...`, `from usecases import ...`.
COPY domain/ ./domain/
COPY models/ ./models/
# La configuration d'architecture, DÉPOSÉE dans le paquet installé.
#
# La roue MedSAM2 livre le code mais aucun `.yaml` — omission de leur `setup.py`. Hydra la
# cherche sous le module `sam2` (leur `sam2/__init__.py` appelle
# `initialize_config_module("sam2")`), donc c'est là qu'elle doit atterrir. Sans elle,
# `build_sam2` n'a aucune structure à donner au state_dict, et le chargement échoue au
# premier clic du médecin plutôt qu'à la construction.
RUN python -c "import pathlib, shutil, sam2; \
    d = pathlib.Path(sam2.__file__).parent / 'configs'; \
    d.mkdir(parents=True, exist_ok=True); \
    shutil.copy('models/configs/sam2.1_hiera_t512.yaml', d); \
    print('configuration SAM2 déposée dans', d)"
COPY imaging/ ./imaging/
COPY measurement/ ./measurement/
# Le lot de sorties : masques, aperçus, profil, rapport (A3).
COPY analysis_bundle/ ./analysis_bundle/
COPY usecases/ ./usecases/
COPY app/ ./app/

# Garde-fou d'IMPORT, à la construction.
#
# `highdicom` a manqué dans une image livrée sans que rien ne le dise : l'analyse rendait
# ses diamètres et ne déposait que deux fichiers sur dix, en annonçant proprement le motif.
# Le repli était correct — c'est justement pourquoi le trou serait passé inaperçu.
#
# Ici, la même omission casse le `docker build`. Une seconde de construction contre un lot
# de sorties amputé en production.
# `app.main` n'est PAS importé ici : il résout le mesureur au chargement, ce qui n'a rien
# à faire dans un build. Ce garde-fou vise les dépendances, pas le démarrage.
RUN python -c "\
import analysis_bundle, imaging.seg_revision, measurement, usecases; \
import highdicom, matplotlib, nibabel, numpy, pydicom, scipy; \
matplotlib.use('Agg'); \
from analysis_bundle import build; \
print('lot de sorties et chaîne de mesure importables')"

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
