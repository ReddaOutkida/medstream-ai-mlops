# ==============================================================================
# Dockerfile Multi-Stage — MedStream AI (Production Ready & Sécurisé)
# Stage 1 : Dépendances production épinglées (--only-binary) & modèle scikit-learn
# Stage 2 : Image runtime slim, non-root, port dynamique Render, Healthcheck
# ==============================================================================

FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --only-binary :all: --no-cache-dir --prefix=/install -r requirements.txt

# Entraînement léger du modèle champion (LogReg-WordChar) pour l'embarquer dans l'image
COPY src/ ./src/
COPY config/ ./config/
RUN PYTHONPATH=/build/src:/install/lib/python3.12/site-packages \
    python -c "import joblib; from sklearn.feature_extraction.text import TfidfVectorizer; from sklearn.linear_model import LogisticRegression; from sklearn.pipeline import FeatureUnion, Pipeline; from medstream.ml.dataset import load_clinical_triage_dataset; x_tr, _, y_tr, _ = load_clinical_triage_dataset(0.25, 42); feat = FeatureUnion([('word', TfidfVectorizer(ngram_range=(1, 2), strip_accents='unicode', sublinear_tf=True, max_features=2000)), ('char', TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), sublinear_tf=True, max_features=3000))]); pipe = Pipeline([('features', feat), ('clf', LogisticRegression(max_iter=1000, random_state=42))]); pipe.fit(x_tr, y_tr); joblib.dump(pipe, '/build/model.joblib')"

# ==============================================================================
# Stage 2 : Runtime de production
# ==============================================================================
FROM python:3.12-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    EXTRACTOR_MODE=local \
    PORT=8000

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY --from=builder /install /usr/local
COPY --from=builder /build/model.joblib /app/model.joblib
COPY src/ ./src/
COPY config/ ./config/
COPY templates/ ./templates/
COPY static/ ./static/

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/health')" || exit 1

CMD ["sh", "-c", "python -m uvicorn medstream.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
