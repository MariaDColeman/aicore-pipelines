# Customer-specific models on AI Core

One shared model image, one isolated deployment per customer, and each deployment learns only from that
customer's own history.

```
                       AI Core (one service instance)
 S/4 of customer A ──► resource group demo-cust-a ── deployment ── TabPFN + A's history (A's bucket)
 S/4 of customer B ──► resource group demo-cust-b ── deployment ── TabPFN + B's history (B's bucket)
                       (header AI-Resource-Group picks the customer)
```

**What makes it customer-specific:** TabPFN learns from labelled example rows (in-context learning). Here those rows
are the customer's own history (`context.csv`), stored in the customer's object store and bound to the deployment as an
AI Core **artifact**. AI Core downloads it into the container at startup. S/4 only sends the rows to score.

The same row gets different answers per customer, because each learned from different history. With the synthetic demo
data in `customers/`:

| Row | demo-cust-a (late deliveries = risk) | demo-cust-b (large orders = risk) |
|---|---|---|
| 7200, US, 2 days late | ok | **risk** |
| 300, EU, 40 days late | **risk** | ok |

**What each customer gets on its own:**

| Separate per customer | Shared |
|---|---|
| Resource group (all its configurations, deployments, artifacts) | AI Core instance + service key |
| Object store secret → its own S3 bucket or prefix | Model image (`tabpfn-aicore:0.2`) and template |
| Deployment (own container, own URL) | Git repo / application |
| History file, with a SHA-256 fingerprint shown by `/v1/health` | |

**Isolation limits (say these out loud to security reviewers):**
- A resource group is a **logical** boundary inside one multi-tenant AI Core instance. Anyone with this AI Core
  service key can reach **every** customer's resource group. For hard separation, use one AI Core instance (and service
  key) per customer; the commands below work unchanged with that customer's key.
- Each customer's S/4 system should hold only its own resource group name, and ideally its own service key.
- The history file is the customer's data at rest in S3. Use a bucket the customer's data is allowed to live in
  (AWS GovCloud), with encryption, and delete it at offboarding.

## Before you start

1. The new image: merge this branch to `main`. GitHub Actions builds `ghcr.io/mariadcoleman/tabpfn-aicore:0.2`.
   Then sync the AI Core application so the new executable `tabpfn-serving-customer` appears:
   `python3 tools/aicore.py sync <app name>` and check with `python3 tools/aicore.py scenarios`.
2. **An S3 bucket in AWS GovCloud plus an access key for it** (one bucket per customer, or one bucket with a prefix per
   customer). This is the one thing the CLI can't create. Ask whoever runs NS2's AWS accounts. Without it AI Core has
   nowhere to keep customer files.
3. Check you're allowed more resource groups: `python3 tools/aicore.py quota` (look at `resourceGroups`).

All commands below are run from the repo folder with `export AICORE_KEY=~/aicore-key.json` set
(see `tools/README.md`).

## Onboard a customer (demo customer A)

```bash
# 1) Resource group for the customer (waits until PROVISIONED, a few minutes)
python3 tools/aicore.py create-rg demo-cust-a --customer demo-cust-a

# 2) Register the customer's bucket in that resource group. Keys come from env vars, never type them as arguments.
export AWS_ACCESS_KEY_ID=...   AWS_SECRET_ACCESS_KEY=...      # paste in your terminal only, not in chat/Git
python3 tools/aicore.py --rg demo-cust-a create-object-store \
    --bucket <bucket> --region us-gov-west-1 --prefix customers/demo-cust-a
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY

# 3) Upload history, register artifact, create configuration, deploy (one command)
python3 tools/aicore.py onboard-customer demo-cust-a TabPFN/customers/demo-cust-a --model tabpfn

# 4) Wait for RUNNING (starter plan: ~5 min), then test
python3 tools/aicore.py --rg demo-cust-a deployments
python3 tools/aicore.py --rg demo-cust-a test-customer <deployment id>
```

Repeat with `demo-cust-b` and compare the two `test-customer` outputs (table above).

`test-customer` first shows `/v1/health`, including `customer_context` (customer name, row count, SHA-256 of the
history file). That fingerprint is your provenance record: it proves which data a deployment learned from.

If the region's S3 endpoint differs (e.g. FIPS), add `--endpoint s3-fips.us-gov-west-1.amazonaws.com`.

## Real customer history

`context.csv` = one header row, one row per historical case, plus a `label` column with the known outcome
(max 3,000 rows). `meta.json` names the customer, the task (`classification` / `regression`) and the target column.
Any S/4 extract works (e.g. a CDS view exported to CSV). **Only real data where NS2 policy and the customer allow it.**

## Calling it from S/4

Same setup as `abap/README.md`; just pass the customer's resource group and call `score( )` (no examples sent):

```abap
DATA(lo_tabpfn) = NEW zcl_tabpfn_client( iv_deployment_id  = '<deployment id>'
                                         iv_resource_group = 'demo-cust-a' ).
DATA(ls_result) = lo_tabpfn->score(
  it_columns = VALUE #( ( `amount` ) ( `region` ) ( `days_late` ) )
  it_rows    = VALUE #( ( VALUE #( ( `7200` ) ( `US` ) ( `2` ) ) ) ) ).
" ls_result-predictions[ 1 ] = 'ok' for demo-cust-a, 'risk' for demo-cust-b
```

## Updating and removing

- **New history:** run `onboard-customer` again. It uploads a new timestamped copy and starts a new deployment;
  once it's RUNNING, switch S/4 to the new ID and `stop` + `delete` the old one. Old copies stay as an audit trail.
- **Offboarding:** `--rg <customer> stop <id>`, `delete <id>`, empty the customer's bucket/prefix, then
  `raw DELETE /v2/admin/resourceGroups/<customer>`.

## Next: the same pattern with NVIDIA

Nemotron works the same way: shared base model in the image, plus a per-customer **LoRA adapter** (a small fine-tuned
add-on, trained with NVIDIA NeMo on that customer's data) bound as the artifact. Blocked until a plan with ≥8 GB RAM
(CPU) or a GPU schedules; run `python3 tools/aicore.py probe-plans` to find one.
