"""TabPFN v2 inference server for SAP AI Core (KServe custom predictor).

TabPFN is an in-context learner: every request carries a small labelled
"train" set plus the rows to score. No training step / artifact is needed.
"""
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

app = FastAPI(title="TabPFN on SAP AI Core")


class TrainSet(BaseModel):
    X: list[list[Any]] = Field(..., description="Rows of feature values (numbers, strings or null)")
    y: list[Any]


class PredictRequest(BaseModel):
    task: Literal["classification", "regression"] = "classification"
    columns: Optional[list[str]] = None
    train: TrainSet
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
    return {"status": "ok", "device": DEVICE, "model": "tabpfn-v2"}


@app.post("/v1/predict")
def predict(req: PredictRequest):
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
            }
        model = TabPFNRegressor(model_path=REG_PATH, **common)
        model.fit(X_train, np.asarray(req.train.y, dtype=float))
        return {"predictions": model.predict(X_test).tolist()}
    except ValueError as e:
        raise HTTPException(400, str(e))
