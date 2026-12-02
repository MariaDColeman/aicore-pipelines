"""Bake TabPFN v2 weights into the image (v2 weights are not license-gated)."""
import sys
from pathlib import Path

from tabpfn.model_loading import ModelVersion, download_model

out = Path(sys.argv[1] if len(sys.argv) > 1 else "/app/models")
out.mkdir(parents=True, exist_ok=True)
for which in ("classifier", "regressor"):
    res = download_model(out / f"tabpfn-v2-{which}.ckpt", version=ModelVersion.V2, which=which)
    if res != "ok":
        raise SystemExit(f"download of {which} failed: {res}")
print("weights ready in", out)
