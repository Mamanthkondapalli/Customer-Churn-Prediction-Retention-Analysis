# Customer Churn Prediction & Retention Analysis

Predict telecom customer churn, identify the behavioral drivers, flag high-risk
segments, and turn feature importance into retention actions.

> **Stack:** Python · SQL · scikit-learn · Streamlit · Plotly · scipy (pandas, matplotlib, seaborn)

## Results
| Model | Accuracy | ROC-AUC |
|-------|----------|---------|
| **Logistic Regression** | **86.3%** | **0.885** |
| Random Forest | 85.6% | 0.871 |

- **Churn rate:** 18.8% · **Top drivers:** tenure, month-to-month contract, charges, support calls.
- **Highest-risk segment:** month-to-month contracts churn at **28.4%** vs 4.2% on two-year.

## What it does
- **Feature engineering & ML** — Logistic Regression + Random Forest pipeline at **86% accuracy / 0.885 ROC-AUC**.
- **A/B test simulation** — two-proportion z-test on a simulated retention discount campaign (**360% ROI**, p < 0.0001).
- **Cohort retention analysis** — survival-style retention curves, contract × tenure heatmap, CLV by segment, chi-square test (χ²=749, p < 0.001).
- **Interactive dashboard** — Streamlit app with KPI cards, filterable charts, and a retention ROI calculator.
- **SQL analysis** — 10 queries covering churn rates, revenue at risk, and high-risk cohort identification.
- **Retention recommendations** — 7 data-backed actions from feature importance & segment analysis → [docs](docs/retention_recommendations.md).

## Layout
```
app.py                        Streamlit dashboard (KPIs, charts, ROI calculator)
src/generate_data.py          synthetic telecom data with planted churn signal
src/churn_pipeline.py         feature eng → LogReg + RF → metrics, importance, segments
src/ab_test_simulation.py     A/B test simulation with z-test, power analysis, business impact
src/cohort_analysis.py        cohort retention curves, CLV estimates, chi-square test
sql/churn_analysis.sql        10 analysis queries (churn by contract/payment/tenure, revenue-at-risk)
notebooks/churn_analysis.py   jupytext EDA notebook
docs/retention_recommendations.md
reports/                      metrics.txt, feature_importance.csv, figures/ (ab_test.png, cohort_retention.png)
```

## Run
```bash
pip install -r requirements.txt
python src/generate_data.py --n 10000 --seed 42
python src/churn_pipeline.py
python src/ab_test_simulation.py
python src/cohort_analysis.py
streamlit run app.py
```

_Data is synthetic and reproducible (`--seed 42`)._
