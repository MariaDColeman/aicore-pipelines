# NVIDIA Nemotron 3.5 Bolt E4B on SAP AI Core

[nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB) is a small
chat/instruction model (8B total, 4B effective parameters, post-trained from Gemma 4 E4B). License: OpenMDW-1.1
(commercial use allowed) + Apache-2.0 for the Gemma base.

It runs in **llama.cpp's `llama-server`**, which exposes an **OpenAI-compatible API**
(`/v1/chat/completions`), the same request format most LLM tools and SDKs already speak.

```
Nemotron/
├── Dockerfile               # llama.cpp server image + the 6.2 GB model file baked in
└── nemotron-serving.yaml    # AI Core ServingTemplate (scenario `nemotron`)
.github/workflows/nemotron-image.yml   # builds ghcr.io/mariadcoleman/nemotron-aicore:0.1-gpu and :0.1-cpu
```

## Tested

Ran locally on CPU (4 cores) with the same settings as the image: loads in seconds, uses ~3.5 GB RAM,
~7 tokens/s, answered a ticket-classification and an arithmetic prompt correctly. Not yet tested on AI Core.

## Which resource plan

Two executables in the same `nemotron` scenario:

| Executable | File | Plan | Notes |
|---|---|---|---|
| `nemotron-serving` | `nemotron-serving.yaml` | `infer.s` (GPU) | Fast. Model is designed for GPUs. |
| `nemotron-serving-cpu` | `nemotron-serving-cpu.yaml` | `basic.8x` (CPU) | Needs **≥ 8 GB RAM** (uses ~5.3 GB; does not load in 4 GB). ~3 tokens/s on 2 cores, faster with more. |

The plan is a **configuration parameter** (`resourcePlan`): when creating the configuration in AI Launchpad, the
parameters page lets you type any plan your instance offers, so no Git change is needed to try another plan.

Both templates allow **30 minutes** for the first start (`serving.knative.dev/progress-deadline`), because the image is
~7 GB. Without it AI Core gives up after ~10 min with `ProgressDeadlineExceeded: Initial scale was never achieved`.

## Deploy in AI Launchpad

Same flow as TabPFN (see `TabPFN/README.md` for screenshots-level detail):

1. Merge to `main`. Wait for GitHub → *Actions* → "Build Nemotron image" to go green (~15 min, the image is big).
2. *Administration → Applications → Add*: name `nemotron-app`, this repo, **Path `Nemotron`**, Revision `HEAD`.
   Wait for *Healthy*.
3. *ML Operations → Configurations → Create*: scenario **nemotron**, executable **nemotron-serving**,
   Next through the empty pages, Create.
4. *Create Deployment* on that configuration. First start takes longer than TabPFN (~5–10 min) because the
   image is ~7 GB. Copy the **Deployment URL** when *Running*.

## Call it

```bash
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" "$AUTH_URL/oauth/token?grant_type=client_credentials" | jq -r .access_token)
curl "$DEPLOYMENT_URL/v1/chat/completions" \
  -H "Authorization: Bearer $TOKEN" -H "AI-Resource-Group: default" -H "Content-Type: application/json" \
  -d '{
        "model": "nemotron-bolt",
        "messages": [{"role": "user", "content": "Classify this support ticket as BILLING, SHIPPING or OTHER: My invoice total is wrong."}],
        "max_tokens": 512,
        "temperature": 1.0, "top_p": 0.95,
        "chat_template_kwargs": {"enable_thinking": false}
      }'
```

- Answer is in `choices[0].message.content`.
- `"enable_thinking": true` (the default if omitted) lets it reason first: better on hard questions, slower.
  Any reasoning text comes back in `choices[0].message.reasoning_content`, not in `content`.
- `GET $DEPLOYMENT_URL/health` returns `{"status":"ok"}` once the model is loaded.

From ABAP it's the same HTTP pattern as in `TabPFN/README.md`, with path
`/v2/inference/deployments/<deployment-id>/v1/chat/completions` and the JSON above.
