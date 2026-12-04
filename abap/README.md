# Calling the AI Core models from S/4HANA (ABAP)

This folder is everything S/4 needs to call your two AI Core deployments:

| File | What it is |
|---|---|
| `zcx_aicore.clas.abap` | Error class used by everything below |
| `zcl_aicore_client.clas.abap` | Generic: gets the OAuth token and calls any AI Core deployment over HTTPS |
| `zcl_tabpfn_client.clas.abap` | TabPFN: `predict( )` for classification / regression |
| `zcl_nemotron_client.clas.abap` | Nemotron: `chat( )` |
| `z_tabpfn_demo.prog.abap` | Test program for TabPFN (same sample as the Mac test) |
| `z_nemotron_demo.prog.abap` | Test program for Nemotron |
| `z_nemotron_customer_demo.prog.abap` | Same supplier note to two customers' own Nemotron deployments, side by side (see `NemotronCustomer/README.md`) |

No secrets are in the code. The AI Core client ID/secret live in S/4's OAuth configuration (`OA2C_CONFIG`).

**Written for:** S/4HANA on-premise or private cloud (classic ABAP, transactions SM59 / STRUST / OA2C_CONFIG).
Public cloud would need a different version (communication arrangement + ABAP Cloud classes); ask if that's your system.

**Checked:** syntax-checked with abaplint (open-source ABAP checker). It can't see SAP's own classes, so calls to
`cl_http_client`, `cl_oauth2_client` and `/ui2/cl_json` were not verified. Activation in S/4 is the real test; if
anything fails to activate, send the error text.

---

## What you need before you start

- **SAP GUI or ADT (Eclipse)** access to the S/4 system, with a developer key, and authorization for SM59, STRUST,
  OA2C_CONFIG and creating Z objects (or someone from Basis to do steps 1–4 with you).
- From the **AI Core service key** (the `aicore-key.json` you downloaded): `clientid`, `clientsecret`, `url`.
- **Deployment IDs** from AI Launchpad → ML Operations → Deployments (the ID column):
  - TabPFN: `d0db504f5863aef1`
  - Nemotron: the ID of whichever Nemotron deployment is RUNNING.

Values used throughout (replace `<url>` with the service key's `url`, e.g. `https://xxxx.authentication....`):

| | Value |
|---|---|
| AI Core API host | `api.ai.aicore.us-gov-west-1.aws.ai.cre.scp.sapns2.us` |
| Token endpoint | `<url>/oauth/token` |
| SM59 destination | `ZAICORE_API` |
| OAuth profile + configuration | `ZAICORE` |
| Resource group | `default` |

## Step 0: Look for an existing setup (2 min)

Your S/4 may already reach this AI Core instance, because there's an ISLM deployment (`islm_dpl_cfg_FIN…`) on it.

- **SM59** → *HTTP Connections to External Server* → look for a destination whose target host is the API host above.
- **OA2C_CONFIG** → see if a configuration with the same client ID exists.

If they exist, **don't change them** (ISLM uses them). Still create your own `ZAICORE_API` / `ZAICORE` below;
it's fewer surprises. Note which SSL PSE the existing destination uses; reuse the same one in step 2.

## Step 1: Trust AI Core's certificates (STRUST)

S/4 must trust the HTTPS certificates of two hosts: the **API host** and the **token host** (from `<url>`).

1. In a browser open `https://api.ai.aicore.us-gov-west-1.aws.ai.cre.scp.sapns2.us` (an error page is fine).
2. Click the padlock → *Certificate* → *Details* → select the **top (root) certificate** in the chain → *Export* as
   Base64 / PEM `.cer`. Also export the **intermediate** certificate (the one in the middle).
3. Do the same for the token host (`<url>` from the service key).
4. Transaction **STRUST** → switch to edit mode (pencil) → double-click **SSL client SSL Client (Standard)** →
   bottom-left *Import certificate* (icon) → choose a `.cer` file → **Add to Certificate List**. Repeat for each file.
5. **Save** (Ctrl+S). Do the same under **SSL client SSL Client Anonymous** to be safe.

> In many company systems Basis already trusts the common public root CAs, and the ISLM setup means these might already
> be imported. If the certificate is already in the list, skip it.

## Step 2: HTTP destination to AI Core (SM59)

1. **SM59** → *Create* → Connection Type **G** (HTTP Connection to External Server) → name `ZAICORE_API`.
2. *Technical Settings*:
   - Target Host: `api.ai.aicore.us-gov-west-1.aws.ai.cre.scp.sapns2.us`
   - Service No.: `443`
   - Path Prefix: *(empty)*
   - HTTP Proxy Options: only if your network needs a proxy; ask Basis or copy from the existing ISLM destination.
3. *Logon & Security*:
   - Logon procedure: **No Logon** (OAuth adds the token in code)
   - Security Options → **SSL: Active**, SSL Certificate: **DEFAULT SSL Client (Standard)** (or what step 0 showed)
4. **Save** → **Connection Test**.
   - **HTTP 401, 403 or 404 = success.** It means network and TLS work; AI Core just wants a token, which the code sends.
   - `ICM_HTTP_SSL_ERROR` / SSL handshake failed → step 1 (missing certificate).
   - `ICM_HTTP_CONNECTION_FAILED` / timeout → network/proxy; ask Basis how the existing ISLM destination reaches AI Core.

## Step 3: OAuth 2.0 client profile (repository object)

The profile is a tiny Z object that OA2C_CONFIG needs.

- **ADT:** right-click your package → *New → Other ABAP Repository Object* → search **OAuth 2.0 Client Profile** →
  name `ZAICORE` → Finish.
- **SAP GUI:** **SE80** → choose your package → right-click → *Create → Other (1) → OAuth 2.0 Client Profile* → name `ZAICORE`.

Settings: *Type of Service Provider* = **DEFAULT**. Leave scopes empty. Save + activate.
(For a quick test, package `$TMP` is fine; nothing gets transported.)

## Step 4: Put the AI Core credentials into OAuth config (OA2C_CONFIG)

1. Transaction **OA2C_CONFIG** (opens a browser page; log in with your S/4 user) → **Create**.
2. Popup: OAuth 2.0 Client Profile **`ZAICORE`**, Configuration Name **`ZAICORE`**,
   OAuth 2.0 Client ID = service key **`clientid`** (the whole thing, including `!` and `|`) → OK.
3. On the details page:
   - Client Secret: service key **`clientsecret`**
   - Authorization Endpoint: `<url>/oauth/authorize` (required field, not used)
   - Token Endpoint: **`<url>/oauth/token`**
   - Client Authentication: **Basic**
   - Resource Access Authentication: **Header Field**
   - Selected Grant Type: **Client Credentials**
   - SSL Client PSE (if shown): the same one as in step 2
4. **Save**.

**Authorization:** the user running the programs needs object **`S_OA2C_USE`** with `PROFILE = ZAICORE`, `ACTVT = 16`.
If you get "not authorized" later, check **SU53** right after the failure.

## Step 5: Create the ABAP objects

Create them in this order (each depends on the ones before). Use package `$TMP` for testing, or a Z package.

**In ADT (easiest):**
1. *File → New → ABAP Class* → name (e.g. `ZCX_AICORE`) → Finish.
2. Select all the generated code, delete it, paste the **entire** content of the matching file from this folder.
3. **Activate** (Ctrl+F3).

| # | Object | Type | File |
|---|---|---|---|
| 1 | `ZCX_AICORE` | Class (exception class; ADT may ask, say yes) | `zcx_aicore.clas.abap` |
| 2 | `ZCL_AICORE_CLIENT` | Class | `zcl_aicore_client.clas.abap` |
| 3 | `ZCL_TABPFN_CLIENT` | Class | `zcl_tabpfn_client.clas.abap` |
| 4 | `ZCL_NEMOTRON_CLIENT` | Class | `zcl_nemotron_client.clas.abap` |
| 5 | `Z_TABPFN_DEMO` | Program (*New → ABAP Program*) | `z_tabpfn_demo.prog.abap` |
| 6 | `Z_NEMOTRON_DEMO` | Program | `z_nemotron_demo.prog.abap` |
| 7 | `Z_NEMOTRON_CUSTOMER_DEMO` | Program | `z_nemotron_customer_demo.prog.abap` |

**In SAP GUI instead:** classes via **SE24** → enter name → *Create* → then button **Source Code-Based** → replace all
with the file content → activate. For `ZCX_AICORE` choose class type **Exception Class** (without message class) on
the create popup. Programs via **SE38** → *Create* → type *Executable program* → paste → activate.

## Step 6: Test

1. **SE38 → `Z_TABPFN_DEMO`** → F8. First tick **p_hlth** (health only) and run: expect
   `{"status":"ok","device":"cpu","model":"tabpfn-v2"}`.
2. Untick it and run again. Expected table:

   | AMOUNT | REGION | DAYS_LATE | PREDICTION | PROBABILITY |
   |---|---|---|---|---|
   | 110 | EU | 1 | ok | ~0.97 |
   | 7200 | US | 40 | risk | ~0.97 |

3. **`Z_NEMOTRON_DEMO`** → enter the Nemotron deployment ID → F8. Expect the answer `BILLING`.
   Tick **p_think** to let it reason first (slower, especially on CPU).

## Troubleshooting

| Message | Meaning / fix |
|---|---|
| `SM59 destination ZAICORE_API could not be used` | Typo in destination name, or no S_ICF authorization for it. |
| `OAuth profile ZAICORE not usable` | Step 3/4 missing, or missing `S_OA2C_USE` (check SU53). |
| `Could not get an AI Core token` | Wrong client ID/secret or token endpoint in OA2C_CONFIG, or token host certificate missing in STRUST. |
| `HTTP call to AI Core failed: …SSL…` | Certificate missing (step 1) or wrong PSE in SM59. |
| `AI Core returned HTTP 404` | Wrong deployment ID, or the deployment isn't RUNNING. |
| `AI Core returned HTTP 403` | Token OK but resource group wrong: `p_rg` must be `default`. |
| `AI Core returned HTTP 503` / timeout | Deployment starting up or overloaded; retry in a minute. |

For deeper HTTP detail: **SMICM** → *Goto → Trace File → Display End* right after a failed call.

## Using TabPFN on real S/4 data

`predict( )` takes plain string rows, so you can feed it any table or CDS view:

```abap
" 1) Historical rows WITH a known outcome = the examples TabPFN learns from (keep <= ~1,000-3,000)
SELECT ... FROM <your CDS view / table> WHERE <outcome is known> INTO TABLE @DATA(lt_hist) UP TO 1000 ROWS.
" 2) Open rows to score
SELECT ... FROM ... WHERE <outcome not known yet> INTO TABLE @DATA(lt_open).

DATA lt_train  TYPE zcl_tabpfn_client=>ty_rows.
DATA lt_labels TYPE string_table.
LOOP AT lt_hist INTO DATA(ls_h).
  APPEND VALUE #( ( |{ ls_h-amount }| ) ( |{ ls_h-country }| ) ( |{ ls_h-payment_terms }| ) ) TO lt_train.
  APPEND |{ ls_h-outcome }| TO lt_labels.
ENDLOOP.
" ... same for lt_open into lt_rows (without the label) ...

DATA(ls_result) = NEW zcl_tabpfn_client( iv_deployment_id = 'd0db504f5863aef1' )->predict(
  it_columns = VALUE #( ( `amount` ) ( `country` ) ( `payment_terms` ) )
  it_train_rows = lt_train  it_train_y = lt_labels  it_rows = lt_rows ).
" ls_result-predictions[ n ] belongs to lt_open[ n ]
```

Tips: use `|{ value }|` to turn numbers/dates into text; leave a cell empty for "unknown" (sent as null);
for regression pass `iv_task = zcl_tabpfn_client=>c_task_regression` and numeric `it_train_y`.

## Later: ISLM

The classes above are the "direct call" route and work without ISLM. Wrapping TabPFN in a custom ISLM intelligent
scenario is a separate step: first check what the *Intelligent Scenarios* Fiori app lets you create in your release
(does a side-by-side scenario accept your own AI Core scenario ID `tabpfn`?).
