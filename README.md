# Customer Churn Prediction & Retention Analysis

Predict telecom customer churn, identify the behavioral drivers, flag high-risk
segments, and turn feature importance into retention actions.

> **Stack:** Python · SQL · scikit-learn (pandas, matplotlib)

## Results
| Model | Accuracy | ROC-AUC |
|-------|----------|---------|
| **Logistic Regression** | **86.3%** | **0.885** |
| Random Forest | 85.6% | 0.871 |

- **Churn rate:** 18.8% · **Top drivers:** tenure, month-to-month contract, charges, support calls.
- **Highest-risk segment:** month-to-month contracts churn at **28.4%** vs 4.2% on two-year.

## What it does
- **Feature engineering & statistical analysis** to surface behavioral churn drivers.
- **Classification models** (Logistic Regression + Random Forest) at **80%+ accuracy**.
- **High-risk segmentation** with per-customer churn probability + risk bands.
- **Actionable retention recommendations** from feature importance & segments → [docs](docs/retention_recommendations.md).

## Layout
```
src/generate_data.py     synthetic telecom data with planted churn signal
src/churn_pipeline.py    feature eng → LogReg + RF → metrics, importance, segments
sql/churn_analysis.sql   10 analysis queries (churn by contract/payment/tenure, revenue-at-risk)
notebooks/churn_analysis.py   jupytext EDA notebook (Copilot-expandable)
docs/retention_recommendations.md
reports/                 metrics.txt, feature_importance.csv, high_risk_segments.csv, figures/
```

## Run
```bash
pip install -r requirements.txt
python src/generate_data.py --n 10000 --seed 42
python src/churn_pipeline.py
# SQL: load data/customers.csv into the schema in sql/churn_analysis.sql, then run the queries
# Notebook: jupytext --to notebook --execute notebooks/churn_analysis.py
```

_Data is synthetic and reproducible (`--seed 42`)._
