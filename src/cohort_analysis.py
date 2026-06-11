"""
Cohort retention analysis module for the Customer Churn Prediction project.

Produces:
  reports/cohort_analysis.txt  — text report with tables and stats
  reports/figures/cohort_retention.png — 3-panel figure

Usage: python src/cohort_analysis.py
"""
from __future__ import annotations

import os
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.stats import chi2_contingency

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "data", "customers.csv")
REP  = os.path.join(ROOT, "reports")
FIG  = os.path.join(REP, "figures")
os.makedirs(FIG, exist_ok=True)

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
df = pd.read_csv(DATA)

# Normalise churn to int just in case it was stored as bool/string
df["churn"] = df["churn"].astype(int)

# ---------------------------------------------------------------------------
# 1. Tenure cohort definitions
# ---------------------------------------------------------------------------
COHORT_BINS   = [0, 3, 6, 12, 24, 48, 72]
COHORT_LABELS = ["0-3 mo", "4-6 mo", "7-12 mo", "13-24 mo", "25-48 mo", "49-72 mo"]

df["tenure_bucket"] = pd.cut(
    df["tenure_months"],
    bins=COHORT_BINS,
    labels=COHORT_LABELS,
    include_lowest=True,
)

# ---------------------------------------------------------------------------
# 2. Cohort summary table
# ---------------------------------------------------------------------------
cohort_summary = (
    df.groupby("tenure_bucket", observed=True)
    .agg(
        n_customers=("churn", "count"),
        churn_rate=("churn", "mean"),
        avg_monthly_charges=("monthly_charges", "mean"),
    )
    .reset_index()
)
cohort_summary["retention_rate"] = 1 - cohort_summary["churn_rate"]

# ---------------------------------------------------------------------------
# 3. Contract x tenure churn matrix
# ---------------------------------------------------------------------------
contract_tenure_matrix = (
    df.groupby(["contract_type", "tenure_bucket"], observed=True)["churn"]
    .mean()
    .unstack("tenure_bucket")
)

# ---------------------------------------------------------------------------
# 4. Chi-square test: contract_type vs churn
# ---------------------------------------------------------------------------
contingency = pd.crosstab(df["contract_type"], df["churn"])
chi2_stat, p_value, dof, expected = chi2_contingency(contingency)

if p_value < 0.001:
    chi2_interpretation = (
        "contract_type and churn are NOT independent "
        "(p < 0.001). The association is highly significant."
    )
elif p_value < 0.05:
    chi2_interpretation = (
        "contract_type and churn are NOT independent "
        f"(p = {p_value:.4f}). The association is significant."
    )
else:
    chi2_interpretation = (
        "No significant association detected between "
        f"contract_type and churn (p = {p_value:.4f})."
    )

# ---------------------------------------------------------------------------
# 5. Customer Lifetime Value estimate
#    CLV = avg_monthly_charges / monthly_churn_rate  (per contract type)
#    Avg charges are taken from non-churned customers;
#    monthly churn rate uses the full cohort so it reflects actual risk.
# ---------------------------------------------------------------------------
clv_rows = []
for contract, grp in df.groupby("contract_type"):
    avg_charge = grp.loc[grp["churn"] == 0, "monthly_charges"].mean()
    monthly_churn_rate = grp["churn"].mean()
    # Guard against divide-by-zero (Two-year churners are very rare)
    clv = avg_charge / monthly_churn_rate if monthly_churn_rate > 0 else np.inf
    clv_rows.append(
        {
            "contract_type": contract,
            "n_customers": len(grp),
            "n_non_churned": int((grp["churn"] == 0).sum()),
            "avg_monthly_charges_non_churned": avg_charge,
            "monthly_churn_rate": monthly_churn_rate,
            "estimated_clv": clv,
        }
    )
clv_df = pd.DataFrame(clv_rows).sort_values("estimated_clv", ascending=False)

# ---------------------------------------------------------------------------
# 6. Key insights (derived programmatically)
# ---------------------------------------------------------------------------
highest_churn_cohort = cohort_summary.loc[
    cohort_summary["churn_rate"].idxmax(), "tenure_bucket"
]
lowest_churn_cohort = cohort_summary.loc[
    cohort_summary["churn_rate"].idxmin(), "tenure_bucket"
]
contract_churn_rates = df.groupby("contract_type")["churn"].mean()
highest_churn_contract = contract_churn_rates.idxmax()
highest_clv_contract = clv_df.iloc[0]["contract_type"]

hc_rate = cohort_summary.loc[
    cohort_summary["tenure_bucket"] == highest_churn_cohort, "churn_rate"
].values[0]
lc_rate = cohort_summary.loc[
    cohort_summary["tenure_bucket"] == lowest_churn_cohort, "churn_rate"
].values[0]

insights = [
    (
        f"Tenure cohort with highest churn: '{highest_churn_cohort}' "
        f"({hc_rate:.1%} churn rate)."
    ),
    (
        f"Tenure cohort with lowest churn: '{lowest_churn_cohort}' "
        f"({lc_rate:.1%} churn rate), confirming that long-tenured "
        "customers are most loyal."
    ),
    (
        f"'{highest_churn_contract}' contract type has the highest overall "
        f"churn rate ({contract_churn_rates[highest_churn_contract]:.1%}), "
        "suggesting short-commitment contracts carry the greatest retention risk."
    ),
    (
        f"'{highest_clv_contract}' contracts yield the highest estimated CLV "
        f"(${clv_df.iloc[0]['estimated_clv']:,.0f}), making them the most "
        "valuable segment for long-term revenue."
    ),
]

# ---------------------------------------------------------------------------
# 7. Write text report
# ---------------------------------------------------------------------------
report_path = os.path.join(REP, "cohort_analysis.txt")

with open(report_path, "w") as fh:
    fh.write("=" * 70 + "\n")
    fh.write("COHORT RETENTION ANALYSIS REPORT\n")
    fh.write("=" * 70 + "\n\n")

    # --- Cohort summary ---
    fh.write("SECTION 1: TENURE COHORT SUMMARY\n")
    fh.write("-" * 70 + "\n")
    display_summary = cohort_summary.copy()
    display_summary["churn_rate"]          = display_summary["churn_rate"].map("{:.2%}".format)
    display_summary["retention_rate"]      = display_summary["retention_rate"].map("{:.2%}".format)
    display_summary["avg_monthly_charges"] = display_summary["avg_monthly_charges"].map("${:.2f}".format)
    fh.write(display_summary.to_string(index=False))
    fh.write("\n\n")

    # --- Contract x tenure matrix ---
    fh.write("SECTION 2: CHURN RATE — CONTRACT TYPE x TENURE BUCKET\n")
    fh.write("-" * 70 + "\n")
    matrix_display = contract_tenure_matrix.copy().map(
        lambda x: f"{x:.2%}" if pd.notna(x) else "N/A"
    )
    fh.write(matrix_display.to_string())
    fh.write("\n\n")

    # --- Chi-square ---
    fh.write("SECTION 3: CHI-SQUARE INDEPENDENCE TEST (contract_type vs churn)\n")
    fh.write("-" * 70 + "\n")
    fh.write(f"  Chi-square statistic : {chi2_stat:.4f}\n")
    fh.write(f"  Degrees of freedom   : {dof}\n")
    fh.write(f"  p-value              : {p_value:.6f}\n")
    fh.write(f"  Interpretation       : {chi2_interpretation}\n")
    fh.write("\n")
    fh.write("  Contingency table (counts):\n")
    fh.write(contingency.to_string())
    fh.write("\n\n")

    # --- CLV ---
    fh.write("SECTION 4: ESTIMATED CUSTOMER LIFETIME VALUE BY CONTRACT TYPE\n")
    fh.write("-" * 70 + "\n")
    clv_display = clv_df.copy()
    clv_display["avg_monthly_charges_non_churned"] = clv_display[
        "avg_monthly_charges_non_churned"
    ].map("${:.2f}".format)
    clv_display["monthly_churn_rate"] = clv_display["monthly_churn_rate"].map("{:.2%}".format)
    clv_display["estimated_clv"] = clv_display["estimated_clv"].map(
        lambda x: f"${x:,.0f}" if np.isfinite(x) else "infinity"
    )
    fh.write(clv_display.to_string(index=False))
    fh.write("\n\n")

    # --- Key insights ---
    fh.write("SECTION 5: KEY INSIGHTS\n")
    fh.write("-" * 70 + "\n")
    for i, insight in enumerate(insights, 1):
        wrapped = textwrap.fill(insight, width=66, subsequent_indent="     ")
        fh.write(f"  {i}. {wrapped}\n")
    fh.write("\n")
    fh.write("=" * 70 + "\n")

# ---------------------------------------------------------------------------
# 8. Build 3-panel figure
# ---------------------------------------------------------------------------
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
fig.suptitle("Cohort Retention Analysis", fontsize=15, fontweight="bold", y=1.01)

# --- Panel 1: Retention rate by tenure cohort (bar chart) ---
ax1 = axes[0]
palette = sns.color_palette("Blues_d", n_colors=len(COHORT_LABELS))
bars = ax1.bar(
    cohort_summary["tenure_bucket"].astype(str),
    cohort_summary["retention_rate"],
    color=palette,
    edgecolor="white",
    linewidth=0.8,
)
ax1.set_ylim(0, 1.12)
ax1.set_xlabel("Tenure Cohort", fontsize=10)
ax1.set_ylabel("Retention Rate", fontsize=10)
ax1.set_title("Panel 1: Retention Rate by Tenure Cohort", fontsize=11, fontweight="bold")
ax1.tick_params(axis="x", rotation=30)
for bar, val in zip(bars, cohort_summary["retention_rate"]):
    ax1.text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height() + 0.01,
        f"{val:.1%}",
        ha="center",
        va="bottom",
        fontsize=8,
    )
ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"{y:.0%}"))

# --- Panel 2: Heatmap of churn rate by contract_type x tenure_bucket ---
ax2 = axes[1]
heatmap_data = contract_tenure_matrix.copy()
# Ensure column order matches cohort label order
ordered_cols = [c for c in COHORT_LABELS if c in heatmap_data.columns]
heatmap_data = heatmap_data[ordered_cols]
vmax = heatmap_data.values[~np.isnan(heatmap_data.values)].max()
sns.heatmap(
    heatmap_data,
    ax=ax2,
    annot=True,
    fmt=".0%",
    cmap="YlOrRd",
    linewidths=0.5,
    linecolor="white",
    cbar_kws={"label": "Churn Rate", "format": "{x:.0%}"},
    vmin=0,
    vmax=max(vmax * 1.05, 0.01),
)
ax2.set_title("Panel 2: Churn Rate — Contract x Tenure", fontsize=11, fontweight="bold")
ax2.set_xlabel("Tenure Bucket", fontsize=10)
ax2.set_ylabel("Contract Type", fontsize=10)
ax2.tick_params(axis="x", rotation=30)
ax2.tick_params(axis="y", rotation=0)

# --- Panel 3: CLV bar chart by contract type ---
ax3 = axes[2]
finite_clv = clv_df[np.isfinite(clv_df["estimated_clv"])].copy()
clv_palette = sns.color_palette("Greens_d", n_colors=len(finite_clv))
clv_bars = ax3.bar(
    finite_clv["contract_type"],
    finite_clv["estimated_clv"],
    color=clv_palette,
    edgecolor="white",
    linewidth=0.8,
)
ax3.set_xlabel("Contract Type", fontsize=10)
ax3.set_ylabel("Estimated CLV ($)", fontsize=10)
ax3.set_title("Panel 3: Estimated CLV by Contract Type", fontsize=11, fontweight="bold")
ax3.tick_params(axis="x", rotation=15)
ax3.yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: f"${y:,.0f}"))
for bar, val in zip(clv_bars, finite_clv["estimated_clv"]):
    ax3.text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height() * 1.01,
        f"${val:,.0f}",
        ha="center",
        va="bottom",
        fontsize=8,
    )

plt.tight_layout()
fig_path = os.path.join(FIG, "cohort_retention.png")
fig.savefig(fig_path, dpi=150, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------------------
# 9. Console summary
# ---------------------------------------------------------------------------
print("=" * 70)
print("COHORT RETENTION ANALYSIS — SUMMARY")
print("=" * 70)
print("\nTenure Cohort Summary:")
print(cohort_summary.to_string(index=False))
print(f"\nChi-square: stat={chi2_stat:.4f}, p={p_value:.6f}, dof={dof}")
print(f"  => {chi2_interpretation}")
print("\nEstimated CLV by Contract Type:")
for _, row in clv_df.iterrows():
    clv_str = (
        f"${row['estimated_clv']:,.0f}" if np.isfinite(row["estimated_clv"]) else "infinity"
    )
    print(
        f"  {row['contract_type']:<20} CLV={clv_str}"
        f"  (monthly churn={row['monthly_churn_rate']:.2%})"
    )
print("\nKey Insights:")
for i, insight in enumerate(insights, 1):
    print(f"  {i}. {textwrap.fill(insight, width=66, subsequent_indent='     ')}")
print(f"\nOutputs written:")
print(f"  {report_path}")
print(f"  {fig_path}")
print("=" * 70)
