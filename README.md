# Customer Churn Prediction & Retention Analysis

![CI](https://github.com/Mamanthkondapalli/Customer-Churn-Prediction-Retention-Analysis/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)

End-to-end machine learning system that predicts customer churn, identifies behavioral drivers, and generates data-driven retention recommendations — built with production engineering practices.

## Results

| Model | Accuracy | ROC-AUC |
|---|---|---|
| **Logistic Regression** | **86.3%** | **0.885** |
| Random Forest | 85.6% | 0.871 |

Month-to-month customers churn at **28.4%** vs 4.2% on two-year contracts. Top driver: tenure — short-tenure customers are 3× more likely to churn.

## Architecture

```mermaid
graph LR
    A[generate_data.py] -->|10k rows| B[customers.csv]
    B --> C[load_and_engineer\nFeature Engineering]
    C --> D[train_and_evaluate\nLogReg + Random Forest]
    D --> E[metrics.txt]
    D --> F[feature_importance.csv]
    D --> G[segment_customers\nLow / Medium / High risk]
    G --> H[high_risk_segments.csv]
```

## Project Structure

```
├── src/
│   ├── generate_data.py      # synthetic telco dataset with planted churn signal
│   └── churn_pipeline.py     # feature eng → training → evaluation → segmentation
├── tests/
│   └── test_pipeline.py      # 14 pytest unit tests
├── sql/
│   └── churn_analysis.sql    # 10 analytical SQL queries
├── docs/
│   └── retention_recommendations.md
├── .github/workflows/ci.yml  # GitHub Actions CI with coverage
├── Dockerfile
└── docker-compose.yml
```

## Quick Start

```bash
# Local
pip install -r requirements.txt
python src/generate_data.py --n 10000 --seed 42
python src/churn_pipeline.py

# Docker
docker-compose up --build

# Tests
pip install pytest pytest-cov
pytest tests/ -v --cov=src
```

## Engineering Highlights

- **Sklearn Pipeline** — preprocessor and model combined to prevent data leakage
- **Stratified split** — preserves class balance across train/test
- **14 unit tests** — data generation, feature engineering, model quality thresholds, segmentation
- **CI quality gate** — GitHub Actions enforces accuracy ≥ 75% and AUC ≥ 0.80 on every commit
- **Dockerized** — reproducible one-command execution

## Resume Bullet Points

- Built end-to-end churn prediction ML system achieving ROC-AUC 0.885 using scikit-learn Pipelines with automated feature engineering and customer risk segmentation across 10K+ records
- Implemented 14-test pytest suite with GitHub Actions CI enforcing model quality gates on every commit, catching regressions before merge
- Containerized ML pipeline with Docker and wrote 10 SQL analytical queries identifying highest-revenue-at-risk customer segments

## Interview Q&A

**Q: How did you prevent data leakage?**
A: `sklearn.Pipeline` fits the `StandardScaler` and `OneHotEncoder` only on training data. The same fitted transformers are applied at test time — no test-set statistics leak into training.

**Q: Why Logistic Regression alongside Random Forest?**
A: LogReg provides a linear baseline and is interpretable for stakeholders. RF captures non-linear interactions. Comparing both validates that complexity is actually adding value (here it marginally does not, suggesting the churn signal is largely linear).

**Q: What would you add to productionize this?**
A: MLflow for experiment tracking and model registry; FastAPI endpoint for real-time predictions; Airflow for scheduled retraining triggered by drift detection.

## Stack

Python 3.11 · scikit-learn · pandas · matplotlib · pytest · Docker · GitHub Actions
