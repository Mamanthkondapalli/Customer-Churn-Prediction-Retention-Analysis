"""
Churn modelling pipeline: feature engineering -> Logistic Regression + Random
Forest -> accuracy/ROC-AUC -> feature importance -> high-risk segmentation.
Exports reports/metrics.txt, reports/feature_importance.csv,
reports/high_risk_segments.csv, reports/figures/*.png.

Usage: python src/churn_pipeline.py
"""
from __future__ import annotations
import os
import logging
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
NUMERIC_FEATURES = [
    "tenure_months", "monthly_charges", "total_charges", "support_calls",
    "num_addon_services", "charges_per_month_tenure", "is_senior",
    "has_partner", "high_support", "new_customer",
]
CATEGORICAL_FEATURES = ["contract_type", "payment_method", "internet_service"]


def load_and_engineer(data_path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(data_path)
    df["charges_per_month_tenure"] = df["total_charges"] / df["tenure_months"].clip(lower=1)
    df["high_support"] = (df["support_calls"] >= 3).astype(int)
    df["new_customer"] = (df["tenure_months"] <= 6).astype(int)
    log.info("Loaded %d rows, churn rate %.1f%%", len(df), df["churn"].mean() * 100)
    return df


def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(), NUMERIC_FEATURES),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
    ])


def train_and_evaluate(
    X_train: pd.DataFrame, y_train: pd.Series,
    X_test: pd.DataFrame, y_test: pd.Series,
) -> tuple[dict[str, Pipeline], dict[str, dict[str, float]]]:
    pre = build_preprocessor()
    model_specs: dict[str, Any] = {
        "LogisticRegression": LogisticRegression(max_iter=1000),
        "RandomForest": RandomForestClassifier(
            n_estimators=300, max_depth=12, min_samples_leaf=15,
            n_jobs=-1, random_state=42,
        ),
    }
    fitted: dict[str, Pipeline] = {}
    metrics: dict[str, dict[str, float]] = {}
    for name, clf in model_specs.items():
        pipe = Pipeline([("pre", pre), ("clf", clf)]).fit(X_train, y_train)
        pred = pipe.predict(X_test)
        proba = pipe.predict_proba(X_test)[:, 1]
        acc = accuracy_score(y_test, pred)
        auc = roc_auc_score(y_test, proba)
        metrics[name] = {"accuracy": round(acc, 4), "roc_auc": round(auc, 4)}
        fitted[name] = pipe
        log.info("%s — accuracy=%.3f  roc_auc=%.3f", name, acc, auc)
        log.info("\n%s", classification_report(y_test, pred, digits=3))
    return fitted, metrics


def save_metrics(metrics: dict[str, dict[str, float]], reports_dir: Path) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"{name}: {m}" for name, m in metrics.items()]
    (reports_dir / "metrics.txt").write_text("\n".join(lines))
    log.info("Metrics saved → %s", reports_dir / "metrics.txt")


def save_feature_importance(
    fitted: dict[str, Pipeline], reports_dir: Path
) -> pd.DataFrame:
    rf = fitted["RandomForest"]
    cat_names = list(
        rf.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(CATEGORICAL_FEATURES)
    )
    all_names = NUMERIC_FEATURES + cat_names
    imp = pd.DataFrame({
        "feature": all_names,
        "importance": rf.named_steps["clf"].feature_importances_,
    }).sort_values("importance", ascending=False)
    imp.to_csv(reports_dir / "feature_importance.csv", index=False)

    fig_dir = reports_dir / "figures"
    fig_dir.mkdir(exist_ok=True)
    top = imp.head(12).iloc[::-1]
    plt.figure(figsize=(8, 6))
    plt.barh(top["feature"], top["importance"], color="#4C78A8")
    plt.title("Top churn drivers (Random Forest importance)")
    plt.tight_layout()
    plt.savefig(fig_dir / "feature_importance.png", dpi=120)
    plt.close()
    return imp


def segment_customers(df: pd.DataFrame, fitted: dict[str, Pipeline]) -> pd.DataFrame:
    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    df = df.copy()
    df["churn_proba"] = fitted["RandomForest"].predict_proba(X)[:, 1]
    df["risk"] = pd.cut(df["churn_proba"], [0, 0.3, 0.6, 1.0], labels=["Low", "Medium", "High"])
    return df


def save_segments(df: pd.DataFrame, reports_dir: Path) -> pd.DataFrame:
    seg = (
        df.groupby("contract_type", observed=True)
        .agg(
            customers=("customer_id", "count"),
            churn_rate=("churn", "mean"),
            avg_proba=("churn_proba", "mean"),
            high_risk=("risk", lambda s: (s == "High").sum()),
        )
        .round(3)
        .sort_values("churn_rate", ascending=False)
    )
    seg.to_csv(reports_dir / "high_risk_segments.csv")
    log.info("Risk bands: %s", df["risk"].value_counts().to_dict())
    return seg


def run(data_path: str | Path = ROOT / "data" / "customers.csv",
        reports_dir: str | Path = ROOT / "reports") -> dict:
    reports_dir = Path(reports_dir)
    df = load_and_engineer(data_path)
    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = df["churn"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )
    fitted, metrics = train_and_evaluate(X_train, y_train, X_test, y_test)
    save_metrics(metrics, reports_dir)
    save_feature_importance(fitted, reports_dir)
    df = segment_customers(df, fitted)
    save_segments(df, reports_dir)
    log.info("Pipeline complete.")
    return {"metrics": metrics, "n_customers": len(df)}


if __name__ == "__main__":
    run()
