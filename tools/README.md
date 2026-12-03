# aicore.py: AI Launchpad from the command line

Everything AI Launchpad did, via the SAP AI Core REST API. Python 3 standard library only, nothing to install.
It only talks to your AI Core tenant, using the service key file you point it at.

## Setup (once)

1. Save the service key JSON (BTP cockpit → AI Core instance → Service Keys) as a file, e.g. `aicore-key.json`.
   Keep it out of Git and out of shared folders.
2. Get the script: download `tools/aicore.py` from GitHub (open it → *Download raw file*).
3. In a terminal, in the folder with both files:
   - Mac/Linux: `export AICORE_KEY=aicore-key.json`
   - Windows PowerShell: `$env:AICORE_KEY="aicore-key.json"`  (use `python` instead of `python3`)
4. `python3 aicore.py overview`

## Launchpad → command

| In AI Launchpad | Command |
|---|---|
| Git Repositories | `python3 aicore.py repos` |
| Applications (+ sync status) | `python3 aicore.py apps` |
| Application details / sync errors | `python3 aicore.py app-status nemotron-app` |
| Sync button | `python3 aicore.py sync nemotron-app` |
| Applications → Create | `python3 aicore.py create-app nemotron-app Nemotron` |
| Scenarios / executables | `python3 aicore.py scenarios` |
| Configurations | `python3 aicore.py configs` |
| Configurations → Create | `python3 aicore.py create-config nemotron-cpu-basic nemotron nemotron-serving-cpu -p resourcePlan=basic` |
| Create Deployment | `python3 aicore.py deploy nemotron-cpu-basic` |
| Deployments list | `python3 aicore.py deployments` |
| Deployment → Status tab | `python3 aicore.py status <deployment-id>` |
| Deployment → Logs tab | `python3 aicore.py logs <deployment-id>` |
| Stop / Delete | `python3 aicore.py stop <id>` then `python3 aicore.py delete <id>` |
| Test TabPFN | `python3 aicore.py test-tabpfn <id>` |
| Ask Nemotron | `python3 aicore.py chat <id> "your question"` (add `--think` for reasoning) |
| Anything else | `python3 aicore.py raw GET /v2/lm/scenarios` |

Other resource group: add `--rg <name>` (default `default`).
