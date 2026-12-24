# syntax=docker/dockerfile:1
# Tahap terpisah: model (sekitar 235 MB) hanya diunduh ulang jika baris di bawah ini berubah.
# Model ikut disimpan di image, jadi saat berjalan tidak perlu mengunduh apa pun.
FROM python:3.13-slim AS model
RUN --mount=type=cache,target=/root/.cache/pip pip install --root-user-action=ignore fastembed==0.10.0
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', cache_dir='/models')" \
    && chmod -R a+rX /models

FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /srv
RUN useradd --create-home --uid 10001 app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt
ENV EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 EMBEDDING_CACHE=/models
COPY --from=model /models /models

FROM base AS test
COPY requirements-dev.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements-dev.txt
COPY app ./app
COPY policies ./policies
COPY tests ./tests
USER app
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS runtime
COPY app ./app
COPY policies ./policies
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
