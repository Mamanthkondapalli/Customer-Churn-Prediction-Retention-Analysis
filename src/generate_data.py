"""
generate_data.py
----------------
Generates synthetic datasets for the Business Intelligence Pipeline project.
Produces:
  data/raw/dim_customers.csv   (~5,000 rows)
  data/raw/dim_products.csv    (~50 rows)
  data/raw/dim_channels.csv    (5 rows)
  data/raw/dim_date.csv        (date spine 2022-01-01 to 2024-12-31)
  data/raw/fact_transactions.csv (>=50,000 rows, total net_revenue >$3M)

Run: python src/generate_data.py
"""

import os
import numpy as np
import pandas as pd
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

RNG = np.random.default_rng(42)
pd.options.mode.chained_assignment = None


# ---------------------------------------------------------------------------
# Helper pools
# ---------------------------------------------------------------------------
FIRST_NAMES = [
    "James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael",
    "Linda", "William", "Barbara", "David", "Elizabeth", "Richard", "Susan",
    "Joseph", "Jessica", "Thomas", "Sarah", "Charles", "Karen", "Christopher",
    "Lisa", "Daniel", "Nancy", "Matthew", "Betty", "Anthony", "Margaret",
    "Mark", "Sandra", "Donald", "Ashley", "Steven", "Dorothy", "Paul",
    "Kimberly", "Andrew", "Emily", "Joshua", "Donna", "Kenneth", "Michelle",
    "Kevin", "Carol", "Brian", "Amanda", "George", "Melissa", "Timothy",
    "Deborah", "Ronald", "Stephanie", "Edward", "Rebecca", "Jason", "Laura",
    "Jeffrey", "Sharon", "Ryan", "Cynthia", "Jacob", "Kathleen", "Gary",
    "Amy", "Nicholas", "Angela", "Eric", "Shirley", "Jonathan", "Anna",
    "Stephen", "Brenda", "Larry", "Pamela", "Justin", "Emma", "Scott",
    "Nicole", "Brandon", "Helen", "Benjamin", "Samantha", "Samuel", "Katherine",
    "Raymond", "Christine", "Gregory", "Debra", "Frank", "Rachel", "Alexander",
    "Carolyn", "Patrick", "Janet", "Jack", "Catherine", "Dennis", "Maria",
    "Jerry", "Heather",
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Lee", "Perez", "Thompson", "White", "Harris", "Sanchez", "Clark",
    "Ramirez", "Lewis", "Robinson", "Walker", "Young", "Allen", "King",
    "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores", "Green",
    "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
    "Carter", "Roberts", "Turner", "Phillips", "Evans", "Collins", "Edwards",
    "Stewart", "Morris", "Morales", "Murphy", "Cook", "Rogers", "Gutierrez",
    "Ortiz", "Morgan", "Cooper", "Peterson", "Bailey", "Reed", "Kelly",
    "Howard", "Ramos", "Kim", "Cox", "Ward", "Richardson", "Watson",
    "Brooks", "Chavez", "Wood", "James", "Bennett", "Gray", "Mendoza",
    "Ruiz", "Hughes", "Price", "Alvarez", "Castillo", "Sanders", "Patel",
    "Myers", "Long", "Ross", "Foster", "Jimenez", "Powell", "Jenkins",
    "Perry", "Russell", "Sullivan", "Bell",
]

EMAIL_DOMAINS = [
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com",
    "protonmail.com", "aol.com", "live.com",
]

PRODUCT_NAMES = [
    "Analytics Pro",        "Analytics Lite",       "Analytics Enterprise",
    "Starter Pack",         "Growth Pack",          "Scale Pack",
    "Enterprise Suite",     "Business Suite",       "Professional Suite",
    "Data Connector",       "Data Bridge",          "Data Hub",
    "Cloud Storage Basic",  "Cloud Storage Plus",   "Cloud Storage Max",
    "API Access Standard",  "API Access Premium",   "API Access Unlimited",
    "Security Shield",      "Security Guard",       "Security Vault",
    "Reporting Engine",     "Dashboard Builder",    "KPI Monitor",
    "CRM Connector",        "ERP Connector",        "Webhook Manager",
    "Support Basic",        "Support Priority",     "Support Enterprise",
    "Training Module",      "Onboarding Kit",       "Implementation Guide",
    "Hardware Sensor v1",   "Hardware Sensor v2",   "Hardware Gateway",
    "Edge Device Mini",     "Edge Device Pro",      "Edge Device Ultra",
    "Consulting Hour",      "Consulting Day",       "Consulting Sprint",
    "Audit Service",        "Migration Service",    "Integration Service",
    "Mobile SDK",           "Desktop Agent",        "Browser Extension",
    "White Label License",  "OEM Bundle",
]

assert len(PRODUCT_NAMES) == 50, "Must have exactly 50 product names"


# ---------------------------------------------------------------------------
# 1. dim_customers
# ---------------------------------------------------------------------------
def generate_customers(n: int = 5000) -> pd.DataFrame:
    print(f"  Generating dim_customers ({n} rows)...")
    ids = [f"C{i:05d}" for i in range(1, n + 1)]

    first = RNG.choice(FIRST_NAMES, size=n)
    last = RNG.choice(LAST_NAMES, size=n)
    domain = RNG.choice(EMAIL_DOMAINS, size=n)
    email = [
        f"{f.lower()}.{l.lower()}{'' if RNG.random() > 0.15 else str(RNG.integers(1, 99))}@{d}"
        for f, l, d in zip(first, last, domain)
    ]

    signup_start = pd.Timestamp("2021-01-01")
    signup_end = pd.Timestamp("2023-12-31")
    days_range = (signup_end - signup_start).days
    signup_dates = pd.to_datetime(
        RNG.integers(0, days_range + 1, size=n), unit="D", origin=signup_start
    ).normalize()

    country = RNG.choice(
        ["US", "UK", "Canada", "Australia", "Germany"],
        size=n,
        p=[0.60, 0.15, 0.10, 0.08, 0.07],
    )
    channel = RNG.choice(
        ["organic", "paid_search", "referral", "social", "email"],
        size=n,
        p=[0.35, 0.25, 0.20, 0.12, 0.08],
    )
    segment = RNG.choice(
        ["Premium", "Standard", "Trial"],
        size=n,
        p=[0.20, 0.60, 0.20],
    )
    age_group = RNG.choice(
        ["18-24", "25-34", "35-44", "45-54", "55+"],
        size=n,
        p=[0.15, 0.30, 0.25, 0.20, 0.10],
    )

    df = pd.DataFrame(
        {
            "customer_id": ids,
            "first_name": first,
            "last_name": last,
            "email": email,
            "signup_date": signup_dates,
            "country": country,
            "channel_acquisition": channel,
            "customer_segment": segment,
            "age_group": age_group,
        }
    )
    return df


# ---------------------------------------------------------------------------
# 2. dim_products
# ---------------------------------------------------------------------------
def generate_products() -> pd.DataFrame:
    print("  Generating dim_products (50 rows)...")
    n = 50
    ids = [f"P{i:03d}" for i in range(1, n + 1)]

    categories = RNG.choice(
        ["Software", "Hardware", "Services", "Consulting"],
        size=n,
        p=[0.40, 0.20, 0.25, 0.15],
    )

    # Price bands by category
    unit_prices = []
    for cat in categories:
        if cat == "Software":
            price = RNG.choice(
                [9.99, 19.99, 29.99, 49.99, 99.99, 199.99, 299.99, 499.99],
            )
        elif cat == "Hardware":
            price = RNG.choice(
                [49.99, 99.99, 149.99, 199.99, 299.99, 399.99, 499.99, 699.99],
            )
        elif cat == "Services":
            price = RNG.choice(
                [99.99, 199.99, 299.99, 499.99, 599.99, 799.99],
            )
        else:  # Consulting
            price = RNG.choice(
                [199.99, 299.99, 499.99, 699.99, 899.99, 999.99],
            )
        unit_prices.append(float(price))

    # cost_price: 60-80% of unit_price
    cost_multiplier = RNG.uniform(0.60, 0.80, size=n)
    cost_prices = [round(u * m, 2) for u, m in zip(unit_prices, cost_multiplier)]

    is_subscription = RNG.choice([True, False], size=n, p=[0.40, 0.60])

    df = pd.DataFrame(
        {
            "product_id": ids,
            "product_name": PRODUCT_NAMES,
            "category": categories,
            "unit_price": unit_prices,
            "cost_price": cost_prices,
            "is_subscription": is_subscription,
        }
    )
    return df


# ---------------------------------------------------------------------------
# 3. dim_channels
# ---------------------------------------------------------------------------
def generate_channels() -> pd.DataFrame:
    print("  Generating dim_channels (5 rows)...")
    data = {
        "channel_id": ["CH001", "CH002", "CH003", "CH004", "CH005"],
        "channel_name": [
            "Organic Search",
            "Paid Search",
            "Referral",
            "Social Media",
            "Email Marketing",
        ],
        "channel_type": ["online", "online", "online", "online", "online"],
        "cost_per_acquisition": [5.00, 42.50, 18.75, 27.00, 12.30],
    }
    return pd.DataFrame(data)


# ---------------------------------------------------------------------------
# 4. dim_date
# ---------------------------------------------------------------------------
US_HOLIDAYS = {
    # New Year's Day
    "2022-01-01", "2023-01-01", "2024-01-01",
    # MLK Day (3rd Monday of January)
    "2022-01-17", "2023-01-16", "2024-01-15",
    # Presidents' Day (3rd Monday of February)
    "2022-02-21", "2023-02-20", "2024-02-19",
    # Memorial Day (last Monday of May)
    "2022-05-30", "2023-05-29", "2024-05-27",
    # Juneteenth
    "2022-06-19", "2023-06-19", "2024-06-19",
    # Independence Day
    "2022-07-04", "2023-07-04", "2024-07-04",
    # Labor Day (1st Monday of September)
    "2022-09-05", "2023-09-04", "2024-09-02",
    # Columbus Day (2nd Monday of October)
    "2022-10-10", "2023-10-09", "2024-10-14",
    # Veterans Day
    "2022-11-11", "2023-11-11", "2024-11-11",
    # Thanksgiving (4th Thursday of November)
    "2022-11-24", "2023-11-23", "2024-11-28",
    # Christmas
    "2022-12-25", "2023-12-25", "2024-12-25",
}


def generate_date_spine() -> pd.DataFrame:
    print("  Generating dim_date (date spine 2022-01-01 to 2024-12-31)...")
    dates = pd.date_range("2022-01-01", "2024-12-31", freq="D")
    holiday_set = {pd.Timestamp(h) for h in US_HOLIDAYS}

    df = pd.DataFrame(
        {
            "date": dates,
            "year": dates.year,
            "quarter": dates.quarter,
            "month": dates.month,
            "month_name": dates.month_name(),
            "week_of_year": dates.isocalendar().week.astype(int),
            "day_of_week": dates.dayofweek + 1,  # 1=Monday … 7=Sunday
            "day_name": dates.day_name(),
            "is_weekend": dates.dayofweek >= 5,
            "is_holiday": dates.isin(holiday_set),
        }
    )
    return df


# ---------------------------------------------------------------------------
# 5. fact_transactions
# ---------------------------------------------------------------------------
def _seasonal_weights(dates: pd.DatetimeIndex) -> np.ndarray:
    """Return per-day sampling weights that boost Q4 by ~30%."""
    weights = np.ones(len(dates))
    q4_mask = dates.month.isin([10, 11, 12])
    weights[q4_mask] = 1.30
    return weights / weights.sum()


def generate_transactions(
    customers: pd.DataFrame,
    products: pd.DataFrame,
    channels: pd.DataFrame,
    min_rows: int = 52000,
) -> pd.DataFrame:
    print(f"  Generating fact_transactions (target >= {min_rows} rows)...")

    txn_start = pd.Timestamp("2022-01-01")
    txn_end = pd.Timestamp("2024-12-31")
    all_dates = pd.date_range(txn_start, txn_end, freq="D")
    date_weights = _seasonal_weights(all_dates)

    channel_map = dict(zip(channels["channel_name"], channels["channel_id"]))
    acquisition_to_channel = {
        "organic": "CH001",
        "paid_search": "CH002",
        "referral": "CH003",
        "social": "CH004",
        "email": "CH005",
    }

    product_prices = dict(zip(products["product_id"], products["unit_price"]))
    product_costs = dict(zip(products["product_id"], products["cost_price"]))
    product_ids = products["product_id"].tolist()

    customer_ids = customers["customer_id"].tolist()
    n_cust = len(customer_ids)

    # Build rows in batches to ensure >= min_rows and revenue > $3M
    rows = []
    txn_counter = 1
    # Track first purchase per customer
    first_purchase_set: set = set()

    # We generate transactions per customer to track first purchase naturally
    # Assign each customer a number of transactions (Poisson-ish)
    # Mean ~11 transactions per customer gives 5000*11 = 55,000 rows
    txn_counts = RNG.integers(1, 30, size=n_cust)
    # Ensure we hit >= min_rows
    while txn_counts.sum() < min_rows:
        txn_counts += RNG.integers(0, 3, size=n_cust)

    for cust_idx, n_txns in enumerate(txn_counts):
        cust_id = customer_ids[cust_idx]
        cust_signup = customers.loc[cust_idx, "signup_date"]
        cust_channel = customers.loc[cust_idx, "channel_acquisition"]
        channel_id = acquisition_to_channel[cust_channel]

        # Transaction dates must be >= signup_date
        valid_mask = all_dates >= cust_signup
        valid_dates = all_dates[valid_mask]
        valid_weights = date_weights[valid_mask]
        if valid_weights.sum() == 0:
            continue
        valid_weights = valid_weights / valid_weights.sum()

        chosen_dates = RNG.choice(valid_dates, size=n_txns, replace=True, p=valid_weights)

        for txn_date in chosen_dates:
            prod_id = RNG.choice(product_ids)
            base_price = product_prices[prod_id]
            cost = product_costs[prod_id]

            quantity = int(RNG.choice([1, 2, 3, 4, 5], p=[0.60, 0.20, 0.10, 0.06, 0.04]))

            # Discount logic (~30% of transactions get a discount)
            if RNG.random() < 0.30:
                discount_pct = float(RNG.choice([0.10, 0.15, 0.20]))
            else:
                discount_pct = 0.0

            # Occasional price variation (5–20% lower than list price) for completed deals
            price_factor = 1.0
            if RNG.random() < 0.10:
                price_factor = RNG.uniform(0.80, 0.95)
            unit_price_actual = round(base_price * price_factor, 2)

            gross_revenue = round(quantity * unit_price_actual, 2)
            net_revenue = round(quantity * unit_price_actual * (1 - discount_pct), 2)
            cost_of_goods = round(quantity * cost, 2)

            status = RNG.choice(
                ["completed", "returned", "pending"],
                p=[0.85, 0.08, 0.07],
            )

            gross_profit = round(net_revenue - cost_of_goods, 2)
            if status == "completed":
                profit_margin = round(gross_profit / net_revenue, 4) if net_revenue != 0 else None
            else:
                profit_margin = None

            is_first = cust_id not in first_purchase_set
            first_purchase_set.add(cust_id)

            rows.append(
                {
                    "transaction_id": f"TXN-{txn_counter:06d}",
                    "customer_id": cust_id,
                    "product_id": prod_id,
                    "channel_id": channel_id,
                    "transaction_date": txn_date,
                    "quantity": quantity,
                    "unit_price": unit_price_actual,
                    "discount_pct": discount_pct,
                    "gross_revenue": gross_revenue,
                    "net_revenue": net_revenue,
                    "transaction_status": status,
                    "is_first_purchase": is_first,
                    "cost_of_goods": cost_of_goods,
                    "gross_profit": gross_profit,
                    "profit_margin": profit_margin,
                }
            )
            txn_counter += 1

    df = pd.DataFrame(rows)
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])

    # Verify revenue target
    completed_rev = df.loc[df["transaction_status"] == "completed", "net_revenue"].sum()
    print(f"    Total net_revenue (completed): ${completed_rev:,.2f}")
    if completed_rev < 3_000_000:
        print("    WARNING: Revenue below $3M target — scaling up prices slightly...")
        scale = 3_100_000 / completed_rev
        for col in ["unit_price", "gross_revenue", "net_revenue", "gross_profit"]:
            df[col] = (df[col] * scale).round(2)
        df["cost_of_goods"] = df["cost_of_goods"].round(2)
        df["profit_margin"] = df.apply(
            lambda r: round(r["gross_profit"] / r["net_revenue"], 4)
            if r["transaction_status"] == "completed" and r["net_revenue"] != 0
            else None,
            axis=1,
        )
        completed_rev = df.loc[df["transaction_status"] == "completed", "net_revenue"].sum()
        print(f"    Adjusted net_revenue (completed): ${completed_rev:,.2f}")

    print(f"    Total transactions generated: {len(df):,}")
    return df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("Data Generation Pipeline")
    print("=" * 60)

    customers = generate_customers(5000)
    products = generate_products()
    channels = generate_channels()
    date_spine = generate_date_spine()
    transactions = generate_transactions(customers, products, channels)

    out = {
        "dim_customers": customers,
        "dim_products": products,
        "dim_channels": channels,
        "dim_date": date_spine,
        "fact_transactions": transactions,
    }

    for name, df in out.items():
        path = RAW_DIR / f"{name}.csv"
        df.to_csv(path, index=False)
        print(f"  Saved {path.name}: {len(df):,} rows")

    print("\nSummary:")
    print(f"  Customers  : {len(customers):,}")
    print(f"  Products   : {len(products):,}")
    print(f"  Channels   : {len(channels):,}")
    print(f"  Date rows  : {len(date_spine):,}")
    print(f"  Transactions: {len(transactions):,}")
    total_rev = transactions.loc[
        transactions["transaction_status"] == "completed", "net_revenue"
    ].sum()
    print(f"  Total completed net_revenue: ${total_rev:,.2f}")
    print("\nData generation complete.")


if __name__ == "__main__":
    main()
