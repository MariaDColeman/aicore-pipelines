# Build:  docker build --platform linux/amd64 -t docker.io/<you>/tabpfn-aicore:0.1 .
# Push:   docker push docker.io/<you>/tabpfn-aicore:0.1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 MODEL_DIR=/app/models HOME=/app \
    TABPFN_MODEL_CACHE_DIR=/app/models TABPFN_DISABLE_TELEMETRY=1
WORKDIR /app

# CPU-only torch keeps the image ~1 GB instead of ~6 GB. For a GPU resource plan
# (infer.s etc.) drop the --index-url line and install the CUDA build instead.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server/ .
RUN python download_weights.py /app/models \
 && useradd -u 1000 -m appuser && chown -R appuser /app
USER 1000

EXPOSE 9001
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "9001", "--workers", "1"]
