"""Unit tests for the churn pipeline."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from generate_data import main as gen_main
from churn_pipeline import (
    build_preprocessor,
    load_and_engineer,
    train_and_evaluate,
    segment_customers,
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
)


@pytest.fixture(scope="session")
def data_file(tmp_path_factory):
    out = tmp_path_factory.mktemp("data") / "customers.csv"
    import sys as _sys
    _sys.argv = ["generate_data.py", "--n", "500", "--seed", "0", "--out", str(out)]
    gen_main()
    return out


@pytest.fixture(scope="session")
def df(data_file):
    return load_and_engineer(data_file)


@pytest.fixture(scope="session")
def trained(df):
    from sklearn.model_selection import train_test_split
    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = df["churn"]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    return train_and_evaluate(X_tr, y_tr, X_te, y_te)


class TestDataGeneration:
    def test_output_file_created(self, data_file):
        assert data_file.exists()

    def test_row_count(self, data_file):
        df = pd.read_csv(data_file)
        assert len(df) == 500

    def test_churn_rate_realistic(self, data_file):
        df = pd.read_csv(data_file)
        rate = df["churn"].mean()
        assert 0.10 < rate < 0.35, f"Churn rate {rate:.2%} outside expected range"

    def test_required_columns(self, data_file):
        df = pd.read_csv(data_file)
        required = {"customer_id", "tenure_months", "monthly_charges", "churn", "contract_type"}
        assert required.issubset(df.columns)

    def test_no_nulls(self, data_file):
        df = pd.read_csv(data_file)
        assert df.isnull().sum().sum() == 0


class TestFeatureEngineering:
    def test_engineered_columns_exist(self, df):
        for col in ["charges_per_month_tenure", "high_support", "new_customer"]:
            assert col in df.columns

    def test_high_support_binary(self, df):
        assert set(df["high_support"].unique()).issubset({0, 1})

    def test_new_customer_logic(self, df):
        new = df[df["new_customer"] == 1]
        assert (new["tenure_months"] <= 6).all()


class TestModelTraining:
    def test_both_models_returned(self, trained):
        fitted, metrics = trained
        assert "LogisticRegression" in fitted
        assert "RandomForest" in fitted

    def test_accuracy_above_threshold(self, trained):
        _, metrics = trained
        for name, m in metrics.items():
            assert m["accuracy"] >= 0.75, f"{name} accuracy {m['accuracy']} below threshold"

    def test_roc_auc_above_threshold(self, trained):
        _, metrics = trained
        for name, m in metrics.items():
            assert m["roc_auc"] >= 0.80, f"{name} AUC {m['roc_auc']} below threshold"

    def test_metrics_keys(self, trained):
        _, metrics = trained
        for m in metrics.values():
            assert "accuracy" in m and "roc_auc" in m


class TestSegmentation:
    def test_risk_column_created(self, df, trained):
        fitted, _ = trained
        segmented = segment_customers(df, fitted)
        assert "risk" in segmented.columns
        assert "churn_proba" in segmented.columns

    def test_risk_tiers(self, df, trained):
        fitted, _ = trained
        segmented = segment_customers(df, fitted)
        assert set(segmented["risk"].dropna().unique()).issubset({"Low", "Medium", "High"})

    def test_probabilities_in_range(self, df, trained):
        fitted, _ = trained
        segmented = segment_customers(df, fitted)
        assert segmented["churn_proba"].between(0, 1).all()
