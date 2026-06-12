"""
Synthetic telecom-style customer dataset with a *planted* churn signal so the
classifier has real structure to learn (target accuracy 80%+).

Drivers of churn (ground truth): short tenure, month-to-month contract, high
monthly charges, many support calls, electronic-check payment, no add-on
services. Output: data/customers.csv  (~10k rows).

Usage: python src/generate_data.py --n 10000 --seed 42
"""
from __future__ import annotations
import argparse, os
import numpy as np, pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "customers.csv")

CONTRACTS = ["Month-to-month", "One year", "Two year"]
PAYMENTS = ["Electronic check", "Mailed check", "Bank transfer", "Credit card"]
INTERNET = ["DSL", "Fiber optic", "No"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=str, default=None)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    n = a.n
    global OUT
    if a.out:
        OUT = a.out

    tenure = rng.integers(0, 73, n)                       # months
    contract = rng.choice(CONTRACTS, n, p=[0.55, 0.25, 0.20])
    payment = rng.choice(PAYMENTS, n, p=[0.35, 0.22, 0.22, 0.21])
    internet = rng.choice(INTERNET, n, p=[0.34, 0.44, 0.22])
    monthly = np.round(rng.normal(70, 30, n).clip(18, 130), 2)
    support_calls = rng.poisson(1.5, n)
    senior = rng.binomial(1, 0.16, n)
    partner = rng.binomial(1, 0.48, n)
    addons = rng.integers(0, 6, n)                        # # of add-on services
    total = np.round(monthly * np.maximum(tenure, 1) * rng.uniform(0.85, 1.0, n), 2)

    # Latent churn propensity (logit) from the drivers.
    z = (
        -1.1
        - 0.075 * tenure
        + 1.7 * (contract == "Month-to-month")
        - 1.2 * (contract == "Two year")
        + 0.02 * (monthly - 70)
        + 0.5 * support_calls
        + 0.75 * (payment == "Electronic check")
        + 0.55 * (internet == "Fiber optic")
        - 0.3 * addons
        + 0.3 * senior
        - 0.2 * partner
        + rng.normal(0, 0.4, n)
    )
    churn_p = 1 / (1 + np.exp(-z))
    churn = (rng.random(n) < churn_p).astype(int)

    df = pd.DataFrame({
        "customer_id": [f"C{100000+i}" for i in range(n)],
        "tenure_months": tenure, "contract_type": contract,
        "payment_method": payment, "internet_service": internet,
        "monthly_charges": monthly, "total_charges": total,
        "support_calls": support_calls, "num_addon_services": addons,
        "is_senior": senior, "has_partner": partner, "churn": churn,
    })
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"Wrote {len(df):,} rows -> {os.path.normpath(OUT)}")
    print(f"Churn rate: {churn.mean():.1%}")


if __name__ == "__main__":
    main()
