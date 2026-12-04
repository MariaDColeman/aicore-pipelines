"""TabPFN v2 inference server for SAP AI Core (KServe custom predictor).

TabPFN is an in-context learner: it learns from a small labelled "train" set.
That set can come in each request, or (customer-specific deployments) from a
customer's stored history that AI Core downloads to CONTEXT_DIR at startup:
  context.csv  header row + labelled rows (target column named in meta.json, default "label")
  meta.json    optional: {"customer": "...", "task": "classification", "target": "label"}
"""
import hashlib
import json
import os
from typing import Any, Literal, Optional

import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from tabpfn import TabPFNClassifier, TabPFNRegressor

MODEL_DIR = os.getenv("MODEL_DIR", "/app/models")
MAX_TRAIN_ROWS = int(os.getenv("MAX_TRAIN_ROWS", "3000"))
MAX_FEATURES = int(os.getenv("MAX_FEATURES", "100"))
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
CLF_PATH = f"{MODEL_DIR}/tabpfn-v2-classifier.ckpt"
REG_PATH = f"{MODEL_DIR}/tabpfn-v2-regressor.ckpt"
CONTEXT_DIR = os.getenv("CONTEXT_DIR", "/mnt/models")


def _load_context():
    """Customer history bound to this deployment (None if the deployment has no artifact)."""
    path = os.path.join(CONTEXT_DIR, "context.csv")
    if not os.path.isfile(path):
        return None
    meta = {}
    if os.path.isfile(os.path.join(CONTEXT_DIR, "meta.json")):
        with open(os.path.join(CONTEXT_DIR, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    df = pd.read_csv(path)
    target = meta.get("target", "label")
    if target not in df.columns:
        raise RuntimeError(f"{path} has no target column '{target}'")
    if len(df) > MAX_TRAIN_ROWS:
        raise RuntimeError(f"{path} has {len(df)} rows; limit is {MAX_TRAIN_ROWS}")
    return {
        "customer": meta.get("customer"),
        "task": meta.get("task", "classification"),
        "columns": [c for c in df.columns if c != target],
        "X": df.drop(columns=[target]).astype(object).where(df.notna(), None).values.tolist(),
        "y": df[target].tolist(),
        "rows": len(df),
        "sha256": sha,
    }


CONTEXT = _load_context()

app = FastAPI(title="TabPFN on SAP AI Core")


class TrainSet(BaseModel):
    X: list[list[Any]] = Field(..., description="Rows of feature values (numbers, strings or null)")
    y: list[Any]


class PredictRequest(BaseModel):
    task: Literal["classification", "regression"] = "classification"
    columns: Optional[list[str]] = None
    train: Optional[TrainSet] = None  # omit to use the customer history bound to this deployment
    X: list[list[Any]]
    categorical_features_indices: Optional[list[int]] = None


def _frame(rows: list[list[Any]], columns: Optional[list[str]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=columns)
    # Numeric-looking columns -> float, everything else -> category
    for c in df.columns:
        conv = pd.to_numeric(df[c], errors="coerce")
        if conv.notna().sum() == df[c].notna().sum():
            df[c] = conv.astype(float)
        else:
            df[c] = df[c].astype("category")
    return df


@app.get("/")
@app.get("/v1/health")
def health():
    out = {"status": "ok", "device": DEVICE, "model": "tabpfn-v2"}
    if CONTEXT:
        out["customer_context"] = {k: CONTEXT[k] for k in ("customer", "task", "columns", "rows", "sha256")}
    return out


@app.post("/v1/predict")
def predict(req: PredictRequest):
    source = "request"
    if req.train is None:
        if not CONTEXT:
            raise HTTPException(400, "no train set in the request and no customer history bound to this deployment")
        source = "customer_context"
        req.task = CONTEXT["task"]
        if req.columns and req.columns != CONTEXT["columns"]:
            missing = set(CONTEXT["columns"]) - set(req.columns)
            if missing:
                raise HTTPException(400, f"rows are missing columns {sorted(missing)}")
            idx = [req.columns.index(c) for c in CONTEXT["columns"]]
            req.X = [[r[i] for i in idx] for r in req.X]
        req.columns = CONTEXT["columns"]
        req.train = TrainSet(X=CONTEXT["X"], y=CONTEXT["y"])
    if len(req.train.X) != len(req.train.y):
        raise HTTPException(400, "train.X and train.y must have the same length")
    if not req.train.X or not req.X:
        raise HTTPException(400, "train.X and X must be non-empty")
    if len(req.train.X) > MAX_TRAIN_ROWS:
        raise HTTPException(413, f"train set limited to {MAX_TRAIN_ROWS} rows")

    full = _frame(req.train.X + req.X, req.columns)
    if full.shape[1] > MAX_FEATURES:
        raise HTTPException(413, f"limited to {MAX_FEATURES} features")
    n = len(req.train.X)
    X_train, X_test = full.iloc[:n], full.iloc[n:]

    common = dict(device=DEVICE, ignore_pretraining_limits=True,
                  categorical_features_indices=req.categorical_features_indices)
    try:
        if req.task == "classification":
            model = TabPFNClassifier(model_path=CLF_PATH, **common)
            model.fit(X_train, np.asarray(req.train.y).astype(str))
            proba = model.predict_proba(X_test)
            classes = [str(c) for c in model.classes_]
            return {
                "predictions": [classes[i] for i in proba.argmax(axis=1)],
                "classes": classes,
                "probabilities": np.round(proba, 6).tolist(),
                "train_source": source,
            }
        model = TabPFNRegressor(model_path=REG_PATH, **common)
        model.fit(X_train, np.asarray(req.train.y, dtype=float))
        return {"predictions": model.predict(X_test).tolist(), "train_source": source}
    except ValueError as e:
        raise HTTPException(400, str(e))
