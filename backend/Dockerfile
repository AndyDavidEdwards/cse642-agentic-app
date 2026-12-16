FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.5.11
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
# Bake the free embedding model (about 70 MB) into the image, so the app works offline and starts fast.
ENV FASTEMBED_CACHE=/opt/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')"
COPY . .

EXPOSE 8000
# 0.0.0.0 so the port can be published; --reload restarts on code edits.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
