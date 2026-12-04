# Per-customer NVIDIA Nemotron for SAP AI Core: Nemotron 3 Nano 4B (Q4_K_M, 2.8 GB) on CPU via llama.cpp,
# behind gateway.py, which applies the customer's profile (bound as an AI Core artifact) and writes audit logs.
# Tested: ~1.7 GB RAM on 1 CPU, so it fits AI Core's smallest resource plans.
# Built by .github/workflows/nemotron-customer-image.yml -> ghcr.io/mariadcoleman/nemotron-customer-aicore:0.1
FROM ghcr.io/ggml-org/llama.cpp:server-b11459

ADD https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-4B-GGUF/resolve/main/NVIDIA-Nemotron3-Nano-4B-Q4_K_M.gguf /models/model.gguf
COPY gateway.py /app/gateway.py
RUN chmod a+r /models/model.gguf /app/gateway.py

# llama-server listens on localhost only; the gateway is the only way in.
ENV LLAMA_ARG_MODEL=/models/model.gguf \
    LLAMA_ARG_ALIAS=nemotron-nano \
    LLAMA_ARG_HOST=127.0.0.1 \
    LLAMA_ARG_PORT=8081 \
    LLAMA_ARG_CTX_SIZE=8192 \
    LLAMA_ARG_N_PARALLEL=1 \
    LLAMA_ARG_N_GPU_LAYERS=0 \
    LLAMA_ARG_JINJA=1 \
    PORT=8080 \
    PROFILE_DIR=/mnt/models

USER 1000:1000
EXPOSE 8080
ENTRYPOINT ["python3", "/app/gateway.py"]
