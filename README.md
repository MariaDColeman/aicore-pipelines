# aicore-pipelines

Templates synced into SAP AI Core via its Git integration.

- `LearningScenarios/` – the "hello pipeline" tutorial (Argo WorkflowTemplate).
- `TabPFN/` – TabPFN v2 tabular model served as an API (KServe ServingTemplate). See [TabPFN/README.md](TabPFN/README.md).
  Customer-specific deployments (one resource group + history per customer): [TabPFN/CUSTOMERS.md](TabPFN/CUSTOMERS.md).
- `NemotronCustomer/` – **NVIDIA Nemotron per customer**: one deployment + profile + audit log per customer, runs on
  the smallest CPU plan. See [NemotronCustomer/README.md](NemotronCustomer/README.md).
- `Nemotron/` – NVIDIA Nemotron 3.5 Bolt E4B chat model, OpenAI-compatible API via llama.cpp. See [Nemotron/README.md](Nemotron/README.md).
- `abap/` – ABAP classes + test programs to call both deployments from S/4HANA, with setup steps. See [abap/README.md](abap/README.md).
- `tools/aicore.py` – command-line replacement for AI Launchpad (repos, apps, configs, deployments, logs, tests). See [tools/README.md](tools/README.md).
