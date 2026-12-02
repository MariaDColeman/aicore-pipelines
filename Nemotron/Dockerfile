# NVIDIA Nemotron 3.5 Bolt E4B (Q4_K_M GGUF, 6.2 GB) served by llama.cpp's llama-server.
# Built automatically by .github/workflows/nemotron-image.yml (GPU and CPU variants).
# The model is baked into the image so AI Core never needs to reach Hugging Face.
ARG BASE=ghcr.io/ggml-org/llama.cpp:server-cuda12-b11459
FROM ${BASE}

ADD https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB/resolve/main/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf /models/model.gguf

# llama-server reads its settings from these env vars; the AI Core YAML can override any of them.
ENV LLAMA_ARG_MODEL=/models/model.gguf \
    LLAMA_ARG_ALIAS=nemotron-bolt \
    LLAMA_ARG_HOST=0.0.0.0 \
    LLAMA_ARG_PORT=8080 \
    LLAMA_ARG_CTX_SIZE=16384 \
    LLAMA_ARG_N_PARALLEL=1 \
    LLAMA_ARG_N_GPU_LAYERS=999 \
    LLAMA_ARG_JINJA=1

EXPOSE 8080
