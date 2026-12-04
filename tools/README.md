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
| Quotas + current usage | `python3 aicore.py quota` |
| Which resource plans really work | `python3 aicore.py probe-plans` (or e.g. `probe-plans basic basic.8x infer.s`) |
| Nemotron per customer | `python3 aicore.py onboard-customer <rg> <folder> --inline` (see [../NemotronCustomer/README.md](../NemotronCustomer/README.md)) |
| Same text to several customers | `python3 aicore.py compare "text" rgA:idA rgB:idB` |
| TabPFN per customer | `python3 aicore.py onboard-customer <rg> <folder> --model tabpfn` (see [../TabPFN/CUSTOMERS.md](../TabPFN/CUSTOMERS.md)) |
| Run any command in a customer's resource group | add `--rg <customer>` before the command |
| Anything else | `python3 aicore.py raw GET /v2/lm/scenarios` |

Other resource group: add `--rg <name>` (default `default`).

## probe-plans

The quota API says how many deployments you may have, but not whether a plan actually gets a machine
(that's what silently failed for Nemotron). `probe-plans` finds out: for each plan it deploys the small TabPFN
image (executable `tabpfn-serving-flex`), waits up to 12 min (`--minutes`), reports
**AVAILABLE / NOT SCHEDULED / rejected**, then stops and deletes the probe. One plan at a time, so it never uses
more than one extra deployment. Default plans: starter, basic, basic.8x, infer.s, infer.m, infer.l
(~1–1.5 h worst case; pass a shorter list to go faster). Probe configurations stay (named `probe-<plan>`), reused next run.
