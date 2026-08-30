FROM python:3.11-slim

WORKDIR /app

# Les poids de TotalSegmentator vivent sur le VOLUME, pas dans l'image (docs/decisions.md
# §11) : le code et les poids n'ont pas le même cycle de vie, et un build qui télécharge
# cesse d'être reproductible. Le service `ml-weights` du compose les y dépose.
ENV TOTALSEG_HOME_DIR=/data/models/totalsegmentator \
    PIP_NO_CACHE_DIR=1

# torch AVANT le reste, et depuis l'index CPU : la roue par défaut embarque CUDA, soit
# plusieurs gigaoctets qui ne serviront jamais sur cette cible. `--index-url` et non
# `--extra-index-url` — cet index n'héberge pas fastapi, il ne doit servir qu'à cette ligne.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

# Dépendances d'abord : cette couche est mise en cache tant que requirements.txt ne change pas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# `domain/` et `measurement/` accompagnent `app/` : le worker importe
# `from domain import stenosis`, `from models import ...`, `from measurement import ...`, `from usecases import ...`.
COPY domain/ ./domain/
COPY models/ ./models/
COPY imaging/ ./imaging/
COPY measurement/ ./measurement/
# Le lot de sorties : masques, aperçus, profil, rapport (A3).
COPY analysis_bundle/ ./analysis_bundle/
COPY usecases/ ./usecases/
COPY app/ ./app/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
