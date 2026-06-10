"""
Churn modelling pipeline: feature engineering -> Logistic Regression + Random
Forest -> accuracy/ROC-AUC -> feature importance -> high-risk segmentation.
Exports reports/metrics.txt, reports/feature_importance.csv,
reports/high_risk_segments.csv, reports/figures/*.png.

Usage: python src/churn_pipeline.py
"""
from __future__ import annotations
import os
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, roc_auc_score, classification_report

ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data", "customers.csv")
REP = os.path.join(ROOT, "reports"); FIG = os.path.join(REP, "figures")
os.makedirs(FIG, exist_ok=True)

df = pd.read_csv(DATA)

# --- feature engineering ---------------------------------------------------
df["charges_per_month_tenure"] = df["total_charges"] / df["tenure_months"].clip(lower=1)
df["high_support"] = (df["support_calls"] >= 3).astype(int)
df["new_customer"] = (df["tenure_months"] <= 6).astype(int)

num = ["tenure_months", "monthly_charges", "total_charges", "support_calls",
       "num_addon_services", "charges_per_month_tenure", "is_senior",
       "has_partner", "high_support", "new_customer"]
cat = ["contract_type", "payment_method", "internet_service"]
X, y = df[num + cat], df["churn"]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

pre = ColumnTransformer([("n", StandardScaler(), num),
                         ("c", OneHotEncoder(handle_unknown="ignore"), cat)])

models = {
    "LogisticRegression": LogisticRegression(max_iter=1000),
    "RandomForest": RandomForestClassifier(n_estimators=300, max_depth=12,
                    min_samples_leaf=15, n_jobs=-1, random_state=42),
}
lines, fitted = [], {}
for name, clf in models.items():
    pipe = Pipeline([("pre", pre), ("clf", clf)]).fit(Xtr, ytr)
    pred, proba = pipe.predict(Xte), pipe.predict_proba(Xte)[:, 1]
    acc, auc = accuracy_score(yte, pred), roc_auc_score(yte, proba)
    lines.append(f"{name}: accuracy={acc:.3f}  roc_auc={auc:.3f}")
    lines.append(classification_report(yte, pred, digits=3))
    fitted[name] = pipe
    print(lines[-2])

with open(os.path.join(REP, "metrics.txt"), "w") as f:
    f.write("\n".join(lines))

# --- feature importance (RF) ----------------------------------------------
rf = fitted["RandomForest"]
names = num + list(rf.named_steps["pre"].named_transformers_["c"].get_feature_names_out(cat))
imp = (pd.DataFrame({"feature": names, "importance": rf.named_steps["clf"].feature_importances_})
       .sort_values("importance", ascending=False))
imp.to_csv(os.path.join(REP, "feature_importance.csv"), index=False)
plt.figure(figsize=(8, 6)); top = imp.head(12).iloc[::-1]
plt.barh(top.feature, top.importance, color="#4C78A8"); plt.title("Churn drivers (RF importance)")
plt.tight_layout(); plt.savefig(os.path.join(FIG, "feature_importance.png"), dpi=120); plt.close()

# --- high-risk segmentation ------------------------------------------------
df["churn_proba"] = rf.predict_proba(X)[:, 1]
df["risk"] = pd.cut(df["churn_proba"], [0, .3, .6, 1], labels=["Low", "Medium", "High"])
seg = (df.groupby("contract_type", observed=True)
       .agg(customers=("customer_id", "count"), churn_rate=("churn", "mean"),
            avg_proba=("churn_proba", "mean"), high_risk=("risk", lambda s: (s == "High").sum()))
       .round(3).sort_values("churn_rate", ascending=False))
seg.to_csv(os.path.join(REP, "high_risk_segments.csv"))
print("\nRisk bands:", df["risk"].value_counts().to_dict())
print("Saved metrics, importance, segments to reports/.")
