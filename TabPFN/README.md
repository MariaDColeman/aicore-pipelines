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

## 1. Test locally

```bash
cd TabPFN
docker build --platform linux/amd64 -t docker.io/<you>/tabpfn-aicore:0.1 .
docker run --rm -p 9001:9001 docker.io/<you>/tabpfn-aicore:0.1
curl localhost:9001/v1/health
```

## 2. Deploy in AI Core

1. `docker push docker.io/<you>/tabpfn-aicore:0.1` (a private repo is fine).
2. **AI Launchpad → Administration → Docker Registry Secrets**: add one named `docker-registry-secret`
   (`{".dockerconfigjson": "{\"auths\":{\"docker.io\":{\"username\":\"<you>\",\"password\":\"<token>\"}}}"}`).
3. Edit `tabpfn-serving.yaml`: set `image:` to your image. Commit + push to this repo.
4. **Administration → Applications**: this repo is probably already connected (from the
   `LearningScenarios/hello_pipeline.yaml` tutorial). Create a **new application** on the same repo with
   path `TabPFN`, revision `HEAD`. Wait for sync status *Healthy*.
5. **ML Operations → Scenarios → `tabpfn`**: create a **Configuration** (executable `tabpfn-serving`, no params/artifacts),
   then **Create Deployment**. When status is *Running*, copy the **Deployment URL**.

Resource plan: `basic` (CPU). `starter` may run out of memory with torch. For bigger inputs switch to `infer.s` (GPU) and
install the CUDA build of torch in the Dockerfile.

## 3. Call it

```bash
TOKEN=$(curl -s -u "$CLIENT_ID:$CLIENT_SECRET" "$AUTH_URL/oauth/token?grant_type=client_credentials" | jq -r .access_token)
curl "$DEPLOYMENT_URL/v1/predict" \
  -H "Authorization: Bearer $TOKEN" -H "AI-Resource-Group: default" -H "Content-Type: application/json" \
  -d @sample.json
```
(`CLIENT_ID`, `CLIENT_SECRET`, `AUTH_URL` = `clientid`, `clientsecret`, `url` from the AI Core service key.)

## 4. Call from S/4HANA (ABAP)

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
