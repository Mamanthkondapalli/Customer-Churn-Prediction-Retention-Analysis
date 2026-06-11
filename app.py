"""
Customer Churn Analytics Dashboard
Streamlit app — reads data/customers.csv and reports/ artefacts produced by
src/churn_pipeline.py.  Run with:  streamlit run app.py
"""
from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

# ---------------------------------------------------------------------------
# Page config (must be the very first Streamlit call)
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Customer Churn Analytics Dashboard",
    page_icon="📉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(ROOT, "data", "customers.csv")
REPORTS_DIR = os.path.join(ROOT, "reports")
METRICS_PATH = os.path.join(REPORTS_DIR, "metrics.txt")
FEATURE_IMP_PATH = os.path.join(REPORTS_DIR, "feature_importance.csv")
HIGH_RISK_PATH = os.path.join(REPORTS_DIR, "high_risk_segments.csv")
FEATURE_FIG_PATH = os.path.join(REPORTS_DIR, "figures", "feature_importance.png")

PALETTE = px.colors.qualitative.Set2


# ---------------------------------------------------------------------------
# Data loading helpers
# ---------------------------------------------------------------------------
@st.cache_data
def load_customers() -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH)
    # Derive engineered columns used by the pipeline (needed for risk calc)
    df["charges_per_month_tenure"] = df["total_charges"] / df["tenure_months"].clip(lower=1)
    df["high_support"] = (df["support_calls"] >= 3).astype(int)
    df["new_customer"] = (df["tenure_months"] <= 6).astype(int)
    return df


@st.cache_data
def load_high_risk_segments() -> pd.DataFrame | None:
    if not os.path.exists(HIGH_RISK_PATH):
        return None
    return pd.read_csv(HIGH_RISK_PATH)


@st.cache_data
def load_feature_importance() -> pd.DataFrame | None:
    if not os.path.exists(FEATURE_IMP_PATH):
        return None
    return pd.read_csv(FEATURE_IMP_PATH)


@st.cache_data
def load_metrics() -> str | None:
    if not os.path.exists(METRICS_PATH):
        return None
    with open(METRICS_PATH) as f:
        return f.read()


def reports_exist() -> bool:
    return all(os.path.exists(p) for p in [METRICS_PATH, FEATURE_IMP_PATH, HIGH_RISK_PATH])


# ---------------------------------------------------------------------------
# Tenure bucket helper
# ---------------------------------------------------------------------------
TENURE_BINS = [0, 6, 12, 24, 48, 72]
TENURE_LABELS = ["0–6 mo", "7–12 mo", "13–24 mo", "25–48 mo", "49+ mo"]


def tenure_bucket(s: pd.Series) -> pd.Categorical:
    return pd.cut(s, bins=TENURE_BINS, labels=TENURE_LABELS, right=True, include_lowest=True)


# ---------------------------------------------------------------------------
# Risk segmentation (lightweight, CSV-only version)
# ---------------------------------------------------------------------------
def compute_risk_bands(df: pd.DataFrame) -> pd.DataFrame:
    """
    Approximate churn_proba using per-customer heuristics derived from the
    pipeline's feature importance ranking, then label Low / Medium / High.
    Used when the model artefacts themselves are not loaded (avoids importing
    sklearn at runtime).
    """
    # Normalise numeric signals to [0,1] scale
    tenure_score = 1 - (df["tenure_months"].clip(0, 72) / 72)
    support_score = (df["support_calls"].clip(0, 10) / 10)
    charge_score = (df["monthly_charges"].clip(0, 150) / 150)
    contract_score = df["contract_type"].map(
        {"Month-to-month": 1.0, "One year": 0.4, "Two year": 0.1}
    ).fillna(0.5)

    proba = (
        0.35 * tenure_score
        + 0.25 * contract_score
        + 0.20 * support_score
        + 0.10 * charge_score
        + 0.10 * df["new_customer"]
    ).clip(0, 1)

    df = df.copy()
    df["churn_proba"] = proba
    df["risk"] = pd.cut(proba, bins=[0, 0.3, 0.6, 1.0], labels=["Low", "Medium", "High"])
    return df


# ---------------------------------------------------------------------------
# Load base data
# ---------------------------------------------------------------------------
df_all = load_customers()
df_risk = compute_risk_bands(df_all)

# ---------------------------------------------------------------------------
# Sidebar — filters
# ---------------------------------------------------------------------------
st.sidebar.title("Filters")

contract_options = sorted(df_all["contract_type"].unique().tolist())
selected_contracts = st.sidebar.multiselect(
    "Contract Type",
    options=contract_options,
    default=contract_options,
)

internet_options = sorted(df_all["internet_service"].unique().tolist())
selected_internet = st.sidebar.multiselect(
    "Internet Service",
    options=internet_options,
    default=internet_options,
)

tenure_min, tenure_max = int(df_all["tenure_months"].min()), int(df_all["tenure_months"].max())
selected_tenure = st.sidebar.slider(
    "Tenure Range (months)",
    min_value=tenure_min,
    max_value=tenure_max,
    value=(tenure_min, tenure_max),
)

# Apply filters
mask = (
    df_risk["contract_type"].isin(selected_contracts)
    & df_risk["internet_service"].isin(selected_internet)
    & df_risk["tenure_months"].between(selected_tenure[0], selected_tenure[1])
)
df = df_risk[mask].copy()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Customer Churn Analytics Dashboard")
st.caption(
    f"Showing **{len(df):,}** of **{len(df_all):,}** customers after filters."
)

# ---------------------------------------------------------------------------
# Pipeline run warning (if reports don't exist)
# ---------------------------------------------------------------------------
if not reports_exist():
    st.warning(
        "Pipeline reports not found. Run `python src/churn_pipeline.py` to generate "
        "feature importance, model metrics, and risk segments."
    )
    if st.button("Run Pipeline Now"):
        pipeline_script = os.path.join(ROOT, "src", "churn_pipeline.py")
        with st.spinner("Training models — this may take ~30 seconds..."):
            result = subprocess.run(
                [sys.executable, pipeline_script],
                capture_output=True,
                text=True,
            )
        if result.returncode == 0:
            st.success("Pipeline completed successfully. Refresh the page to load all sections.")
            st.cache_data.clear()
        else:
            st.error(f"Pipeline failed:\n```\n{result.stderr[-2000:]}\n```")

# ---------------------------------------------------------------------------
# Section 1 — KPI Row
# ---------------------------------------------------------------------------
total_customers = len(df)
churned = df["churn"].sum()
churn_rate = churned / total_customers * 100 if total_customers else 0.0
avg_monthly_charge = df["monthly_charges"].mean() if total_customers else 0.0
revenue_at_risk = churned * avg_monthly_charge * 12  # annualised

k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Customers", f"{total_customers:,}")
k2.metric("Churn Rate", f"{churn_rate:.1f}%")
k3.metric("Avg Monthly Charge", f"${avg_monthly_charge:,.2f}")
k4.metric("Revenue at Risk (Annual)", f"${revenue_at_risk:,.0f}")

st.divider()

# ---------------------------------------------------------------------------
# Section 2 — Churn Distribution (Contract Type & Payment Method)
# ---------------------------------------------------------------------------
st.subheader("Churn Distribution")

col_left, col_right = st.columns(2)

with col_left:
    contract_churn = (
        df.groupby("contract_type")["churn"]
        .agg(churn_rate="mean", count="count")
        .reset_index()
    )
    contract_churn["churn_rate_pct"] = contract_churn["churn_rate"] * 100

    fig_contract = px.bar(
        contract_churn,
        x="contract_type",
        y="churn_rate_pct",
        text=contract_churn["churn_rate_pct"].map("{:.1f}%".format),
        labels={"contract_type": "Contract Type", "churn_rate_pct": "Churn Rate (%)"},
        title="Churn Rate by Contract Type",
        color="contract_type",
        color_discrete_sequence=PALETTE,
    )
    fig_contract.update_traces(textposition="outside")
    fig_contract.update_layout(showlegend=False, yaxis_ticksuffix="%")
    st.plotly_chart(fig_contract, use_container_width=True)

with col_right:
    payment_churn = (
        df.groupby("payment_method")["churn"]
        .agg(churn_rate="mean", count="count")
        .reset_index()
        .sort_values("churn_rate", ascending=False)
    )
    payment_churn["churn_rate_pct"] = payment_churn["churn_rate"] * 100

    fig_payment = px.bar(
        payment_churn,
        x="payment_method",
        y="churn_rate_pct",
        text=payment_churn["churn_rate_pct"].map("{:.1f}%".format),
        labels={"payment_method": "Payment Method", "churn_rate_pct": "Churn Rate (%)"},
        title="Churn Rate by Payment Method",
        color="payment_method",
        color_discrete_sequence=PALETTE,
    )
    fig_payment.update_traces(textposition="outside")
    fig_payment.update_layout(showlegend=False, yaxis_ticksuffix="%")
    st.plotly_chart(fig_payment, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Section 3 — Tenure & Charges Analysis
# ---------------------------------------------------------------------------
st.subheader("Tenure & Charges Analysis")

col_box, col_line = st.columns(2)

with col_box:
    df_box = df.copy()
    df_box["Churn Status"] = df_box["churn"].map({0: "Retained", 1: "Churned"})

    fig_box = px.box(
        df_box,
        x="Churn Status",
        y="monthly_charges",
        color="Churn Status",
        color_discrete_sequence=[PALETTE[1], PALETTE[0]],
        labels={"monthly_charges": "Monthly Charges ($)"},
        title="Monthly Charges: Churned vs Retained",
        points=False,
    )
    fig_box.update_layout(showlegend=False)
    st.plotly_chart(fig_box, use_container_width=True)

with col_line:
    df_tenure = df.copy()
    df_tenure["tenure_bucket"] = tenure_bucket(df_tenure["tenure_months"])
    tenure_churn = (
        df_tenure.groupby("tenure_bucket", observed=True)["churn"]
        .agg(churn_rate="mean", count="count")
        .reset_index()
    )
    tenure_churn["churn_rate_pct"] = tenure_churn["churn_rate"] * 100

    fig_tenure = px.line(
        tenure_churn,
        x="tenure_bucket",
        y="churn_rate_pct",
        markers=True,
        labels={"tenure_bucket": "Tenure Bucket", "churn_rate_pct": "Churn Rate (%)"},
        title="Churn Rate by Tenure Bucket",
        color_discrete_sequence=[PALETTE[2]],
        text=tenure_churn["churn_rate_pct"].map("{:.1f}%".format),
    )
    fig_tenure.update_traces(textposition="top center")
    fig_tenure.update_layout(yaxis_ticksuffix="%")
    st.plotly_chart(fig_tenure, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Section 4 — Risk Segmentation
# ---------------------------------------------------------------------------
st.subheader("Risk Segmentation")

col_seg_table, col_seg_chart = st.columns([1.4, 1])

with col_seg_table:
    seg_df = load_high_risk_segments()
    if seg_df is not None:
        st.markdown("**High-Risk Segments (from pipeline)**")
        # Style: highlight high churn_rate rows
        def highlight_risk(row):
            color = ""
            if row.get("churn_rate", 0) > 0.2:
                color = "background-color: #ffd6d6"
            elif row.get("churn_rate", 0) > 0.1:
                color = "background-color: #fff3cd"
            return [color] * len(row)

        styled = seg_df.style.apply(highlight_risk, axis=1).format(
            {"churn_rate": "{:.1%}", "avg_proba": "{:.3f}"}
        )
        st.dataframe(styled, use_container_width=True, hide_index=False)
    else:
        st.info("Run the pipeline to generate high-risk segment data.")

with col_seg_chart:
    # Risk bands derived on-the-fly from filtered df
    risk_counts = (
        df["risk"]
        .value_counts()
        .reindex(["Low", "Medium", "High"], fill_value=0)
        .reset_index()
    )
    risk_counts.columns = ["Risk Band", "Customers"]

    fig_risk = px.bar(
        risk_counts,
        x="Risk Band",
        y="Customers",
        color="Risk Band",
        color_discrete_map={"Low": PALETTE[1], "Medium": PALETTE[4], "High": PALETTE[0]},
        title="Customers by Risk Band (filtered)",
        text="Customers",
    )
    fig_risk.update_traces(textposition="outside")
    fig_risk.update_layout(showlegend=False)
    st.plotly_chart(fig_risk, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Section 5 — Feature Importance (if pipeline has been run)
# ---------------------------------------------------------------------------
fi_df = load_feature_importance()
if fi_df is not None:
    st.subheader("Top Churn Drivers (Random Forest Feature Importance)")
    top_fi = fi_df.head(12).iloc[::-1].copy()
    fig_fi = px.bar(
        top_fi,
        x="importance",
        y="feature",
        orientation="h",
        labels={"importance": "Importance", "feature": "Feature"},
        title="Top 12 Features",
        color="importance",
        color_continuous_scale="Blues",
    )
    fig_fi.update_layout(coloraxis_showscale=False, yaxis_title="")
    st.plotly_chart(fig_fi, use_container_width=True)
    st.divider()

# ---------------------------------------------------------------------------
# Section 6 — Model Performance (collapsible)
# ---------------------------------------------------------------------------
metrics_text = load_metrics()
if metrics_text:
    with st.expander("Model Performance Metrics", expanded=False):
        st.code(metrics_text, language="text")

# ---------------------------------------------------------------------------
# Section 7 — Retention ROI Calculator (expander)
# ---------------------------------------------------------------------------
st.subheader("Retention ROI Calculator")

with st.expander("Open ROI Calculator", expanded=True):
    high_risk_count = int((df["risk"] == "High").sum())
    st.caption(
        f"There are **{high_risk_count:,}** high-risk customers in the current filtered view."
    )

    roi_col1, roi_col2, roi_col3 = st.columns(3)

    with roi_col1:
        pct_targeted = st.slider(
            "% of high-risk customers to target",
            min_value=0,
            max_value=100,
            value=50,
            step=5,
            format="%d%%",
        )

    with roi_col2:
        cost_per_customer = st.number_input(
            "Campaign cost per customer ($)",
            min_value=0,
            max_value=10_000,
            value=50,
            step=5,
        )

    with roi_col3:
        churn_reduction_pct = st.slider(
            "Expected churn reduction (%)",
            min_value=0,
            max_value=100,
            value=30,
            step=5,
            format="%d%%",
        )

    # Calculations
    customers_targeted = int(high_risk_count * pct_targeted / 100)
    customers_saved = int(customers_targeted * churn_reduction_pct / 100)
    campaign_cost = customers_targeted * cost_per_customer
    avg_charge_filtered = df["monthly_charges"].mean() if len(df) else 0.0
    revenue_protected = customers_saved * avg_charge_filtered * 12  # annualised
    net_roi = revenue_protected - campaign_cost

    st.markdown("---")
    res1, res2, res3, res4 = st.columns(4)
    res1.metric("Customers Targeted", f"{customers_targeted:,}")
    res2.metric("Customers Saved", f"{customers_saved:,}")
    res3.metric("Revenue Protected (Annual)", f"${revenue_protected:,.0f}")
    res4.metric(
        "Net ROI",
        f"${net_roi:,.0f}",
        delta=f"Campaign cost: ${campaign_cost:,.0f}",
        delta_color="inverse",
    )

    if customers_targeted > 0:
        roi_ratio = net_roi / campaign_cost if campaign_cost > 0 else float("inf")
        if net_roi > 0:
            st.success(
                f"Positive ROI of **{roi_ratio:.1f}x** — for every $1 spent on the campaign, "
                f"you protect **${roi_ratio:.2f}** in annual revenue."
            )
        elif net_roi == 0:
            st.info("Break-even scenario — campaign cost equals projected revenue protected.")
        else:
            st.warning(
                "Negative ROI under these assumptions. "
                "Consider increasing churn reduction effectiveness or lowering campaign cost."
            )

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown(
    "<hr><p style='text-align:center;color:grey;font-size:0.8em;'>"
    "Customer Churn Analytics Dashboard &nbsp;|&nbsp; "
    "Data: data/customers.csv &nbsp;|&nbsp; "
    "Model: src/churn_pipeline.py"
    "</p>",
    unsafe_allow_html=True,
)
