# TabPFN v2 on SAP AI Core → callable from S/4HANA

[TabPFN](https://github.com/PriorLabs/TabPFN) is a tiny (~30–45 MB) tabular foundation model from Prior Labs.
It does classification and regression **in-context**: each request sends a small labelled
example set plus the rows to score, so there is no training job to run in AI Core.

Uses **v2** weights: they download without a license token (v2.5+ need a Prior Labs account + `TABPFN_TOKEN`
and have a non-commercial license). v2 is Apache-2.0 with an attribution clause, so credit TabPFN if you ship it.

```
TabPFN/
├── Dockerfile               # CPU image, weights baked in at build time
├── tabpfn-serving.yaml      # AI Core ServingTemplate (KServe)
└── server/
    ├── app.py               # FastAPI: GET /v1/health, POST /v1/predict
    ├── download_weights.py
    └── requirements.txt
```

## API

`POST {deploymentUrl}/v1/predict`

```json
{
  "task": "classification",                     // or "regression"
  "columns": ["amount", "region", "days_late"], // optional
  "train": {
    "X": [[100, "EU", 0], [5000, "US", 30], [120, "EU", 2], [7000, "US", 45]],
    "y": ["ok", "risk", "ok", "risk"]
  },
  "X": [[110, "EU", 1], [7200, "US", 40]]
}
```
→ `{"predictions": ["ok","risk"], "classes": ["ok","risk"], "probabilities": [[0.99,0.01],[0.02,0.98]]}`

Strings become categorical features, `null` is allowed. Keep the train set ≲ 1–3k rows on CPU
(`MAX_TRAIN_ROWS`, default 3000).

## How the pieces fit (no Docker knowledge needed)

- **Container image** = the server code + Python + model files packed into one downloadable bundle.
  AI Core only runs images; it can't run code straight from Git.
- **Registry** = where images are stored. We use GitHub's (`ghcr.io`), so no Docker Hub account.
  `.github/workflows/tabpfn-image.yml` rebuilds and publishes the image automatically whenever `TabPFN/` changes.
- **Serving template** (`tabpfn-serving.yaml`) = tells AI Core "run this image as a web API".
  AI Core reads it from this Git repo.

## Deploy in AI Core: step by step

All clicks are in **SAP AI Launchpad**. In the top-left, pick your AI Core connection and the `default`
resource group.

**Step 1: Merge this branch into `main`.** Open the PR on GitHub and click *Merge*. AI Core reads `main`.

**Step 2: Check the image is built.** GitHub → repo → *Actions* tab → "Build TabPFN image" has a green check.
Then GitHub → your profile → *Packages* → `tabpfn-aicore` → *Package settings* → **Change visibility → Public**
(skip if it already says Public). That lets AI Core download it without a password.

**Step 3: Connect the folder to AI Core.**
- *Administration → Git Repositories*: you should already see this repo (from the hello-pipeline tutorial).
  If not: *Add* → URL `https://github.com/MariaDColeman/aicore-pipelines`, your GitHub username, and a
  GitHub personal access token as the password.
- *Administration → Applications → Add*: Name `tabpfn-app`, repository URL as above, **Path `TabPFN`**,
  Revision `HEAD`. Save.
- Wait 1–3 min until the application shows sync status **Synced/Healthy**. If it shows an error, click it and read the message.

**Step 4: Create a configuration.** *ML Operations → Configurations → Create*:
name `tabpfn-config`, scenario **tabpfn**, version `0.1.0`, executable **tabpfn-serving**. Click *Next* through
the empty parameter/artifact pages → *Create*.

**Step 5: Deploy.** On that configuration click **Create Deployment** → keep defaults → *Create*.
Status goes *Unknown → Pending → Running* (first start ~5 min while it downloads the image).
Copy the **Deployment URL** shown when it's *Running*.

**Step 6: Test it.** See "Call it" below. The `starter` plan (1 CPU) is enough; requests with ~1,000
example rows take tens of seconds on it. If the deployment keeps restarting, change `starter` to `basic` in
`tabpfn-serving.yaml`, merge, and create a new deployment.

**Updating later:** change code in `TabPFN/`, merge. GitHub rebuilds the image. To pick it up, stop the
deployment and create a new one (or bump the tag `0.1` in both the workflow and the YAML).

## Call it

Run this in a terminal (Mac Terminal works) from the `TabPFN` folder. Fill the four values from the
AI Core **service key** (BTP cockpit → your subaccount → Instances → AI Core instance → Service Keys) and the
Deployment URL from step 5:

```bash
CLIENT_ID='...'       # "clientid"
CLIENT_SECRET='...'   # "clientsecret"
AUTH_URL='...'        # "url" (ends in authentication...hana.ondemand.com)
DEPLOYMENT_URL='...'  # from AI Launchpad
```

```bash
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" "$AUTH_URL/oauth/token?grant_type=client_credentials" | jq -r .access_token)
curl "$DEPLOYMENT_URL/v1/predict" \
  -H "Authorization: Bearer $TOKEN" -H "AI-Resource-Group: default" -H "Content-Type: application/json" \
  -d @sample.json
```
(`CLIENT_ID`, `CLIENT_SECRET`, `AUTH_URL` = `clientid`, `clientsecret`, `url` from the AI Core service key.)

## Call from S/4HANA (ABAP)

The simplest route is a plain HTTPS call through a destination that handles OAuth client credentials:

- **On-prem / private cloud**: SM59 type G destination to the AI Core API host
  (`api.ai.<region>.ml.hana.ondemand.com`, SSL active, server cert in STRUST) + OAuth client profile
  (OA2C_CONFIG) with the service-key credentials. Never hard-code the client secret in ABAP.
- **Public cloud / ABAP Cloud**: communication scenario + arrangement with an outbound OAuth2 client-credentials user.

```abap
DATA(lo_dest) = cl_http_destination_provider=>create_by_comm_arrangement(
                  comm_scenario = 'Z_AICORE_TABPFN' ).   " or create_by_http_destination( 'Z_AICORE' )
DATA(lo_client) = cl_web_http_client_manager=>create_by_http_destination( lo_dest ).
DATA(lo_req)    = lo_client->get_http_request( ).
lo_req->set_uri_path( '/v2/inference/deployments/<deployment-id>/v1/predict' ).
lo_req->set_header_fields( VALUE #( ( name = 'AI-Resource-Group' value = 'default' )
                                    ( name = 'Content-Type'      value = 'application/json' ) ) ).
lo_req->set_text( lv_json ).   " build with /ui2/cl_json=>serialize( ... pretty_name = /ui2/cl_json=>pretty_mode-low_case )
DATA(lo_resp) = lo_client->execute( if_web_http_client=>post ).
" lo_resp->get_status( )-code / lo_resp->get_text( ) -> /ui2/cl_json=>deserialize( ... )
```

### ISLM

ISLM *side-by-side* scenarios use AI Core as the runtime, but ISLM expects to drive the lifecycle itself
(training executable + serving executable, data extraction via ISLM, scenario/executable IDs registered
in the *Intelligent Scenarios* app). Because TabPFN has no training step, the practical path is:

1. Get the direct ABAP call above working (this proves auth, network, payload).
2. If you want ISLM governance (activation, monitoring), create a side-by-side intelligent scenario that
   points at scenario ID `tabpfn` / executable `tabpfn-serving` and check what your release requires —
   you may need a trivial "training" WorkflowTemplate that just packages the reference data set as an
   artifact, and have the server read it instead of taking `train` in each request.
