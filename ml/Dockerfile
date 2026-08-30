FROM python:3.11-slim

WORKDIR /app

# Dépendances d'abord : cette couche est mise en cache tant que requirements.txt ne change pas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# `domain/` et `measurement/` accompagnent `app/` : le worker importe
# `from domain import stenosis`, `from models import ...`, `from measurement import ...`, `from usecases import ...`.
COPY domain/ ./domain/
COPY models/ ./models/
COPY imaging/ ./imaging/
COPY measurement/ ./measurement/
COPY usecases/ ./usecases/
COPY app/ ./app/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
