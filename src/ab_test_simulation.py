"""
A/B Test Simulation Module — Customer Churn Retention Intervention
===================================================================
Business scenario:
    Offer a 20% discount for 3 months to randomly selected Month-to-Month
    customers to see whether it reduces churn.

Outputs:
    reports/ab_test_results.txt   — text report
    reports/figures/ab_test.png   — 2-panel visualisation
"""

import matplotlib
matplotlib.use("Agg")  # non-interactive backend must be set before any pyplot import

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from scipy import stats

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
RANDOM_SEED = 42
DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "customers.csv")
REPORT_DIR = os.path.join(os.path.dirname(__file__), "..", "reports")
FIGURES_DIR = os.path.join(REPORT_DIR, "figures")
REPORT_PATH = os.path.join(REPORT_DIR, "ab_test_results.txt")
FIGURE_PATH = os.path.join(FIGURES_DIR, "ab_test.png")

TREATMENT_EFFECT = 0.75   # treatment churn rate = baseline * 0.75  (25 % relative reduction)
COST_PER_CUSTOMER = 15.0  # £/$ campaign cost per treated customer
ALPHA = 0.05              # significance level
MONTHS_PER_YEAR = 12


# ---------------------------------------------------------------------------
# 1. Load data
# ---------------------------------------------------------------------------
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    return df


# ---------------------------------------------------------------------------
# 2. Define experiment population
# ---------------------------------------------------------------------------
def get_experiment_population(df: pd.DataFrame) -> pd.DataFrame:
    """Return only Month-to-Month contract customers."""
    return df[df["contract_type"] == "Month-to-month"].copy()


# ---------------------------------------------------------------------------
# 3. A/B assignment (50/50 random split)
# ---------------------------------------------------------------------------
def assign_ab_groups(df: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    df = df.copy()
    df["group"] = rng.choice(["control", "treatment"], size=len(df), p=[0.5, 0.5])
    return df


# ---------------------------------------------------------------------------
# 4. Simulate treatment effect
# ---------------------------------------------------------------------------
def simulate_treatment_effect(df: pd.DataFrame, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """
    For treatment group customers, re-simulate churn using
    baseline_churn_rate * TREATMENT_EFFECT, adding a tiny Gaussian noise
    per customer to make it feel like individual-level variation.
    Control group keeps the original observed churn label.
    """
    rng = np.random.default_rng(seed + 1)  # different seed for independence

    df = df.copy()
    baseline_rate = df["churn"].mean()

    treatment_mask = df["group"] == "treatment"
    n_treatment = treatment_mask.sum()

    # Adjusted probability for each treatment customer with a small noise term
    noise = rng.normal(loc=0.0, scale=0.005, size=n_treatment)
    p_treatment = np.clip(baseline_rate * TREATMENT_EFFECT + noise, 0.0, 1.0)

    # Draw new binary churn outcome
    simulated_churn = rng.binomial(n=1, p=p_treatment).astype(int)

    df.loc[treatment_mask, "churn_simulated"] = simulated_churn
    df.loc[~treatment_mask, "churn_simulated"] = df.loc[~treatment_mask, "churn"].values

    df["churn_simulated"] = df["churn_simulated"].astype(int)
    return df


# ---------------------------------------------------------------------------
# 5. Statistical test (two-proportion z-test)
# ---------------------------------------------------------------------------
def two_proportion_z_test(
    n_control: int,
    n_treatment: int,
    churned_control: int,
    churned_treatment: int,
    alpha: float = ALPHA,
) -> dict:
    """
    H0: p_control == p_treatment
    H1: p_control != p_treatment  (two-tailed)
    Returns dict with z_stat, p_value, ci_lower, ci_upper, is_significant,
    pooled_rate, mde.
    """
    p_c = churned_control / n_control
    p_t = churned_treatment / n_treatment
    p_pool = (churned_control + churned_treatment) / (n_control + n_treatment)

    se_pooled = np.sqrt(p_pool * (1 - p_pool) * (1 / n_control + 1 / n_treatment))
    z_stat = (p_c - p_t) / se_pooled

    # Two-tailed p-value
    p_value = 2 * (1 - stats.norm.cdf(abs(z_stat)))

    # 95% CI for the difference (p_control - p_treatment)
    se_unpooled = np.sqrt(p_c * (1 - p_c) / n_control + p_t * (1 - p_t) / n_treatment)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    diff = p_c - p_t
    ci_lower = diff - z_crit * se_unpooled
    ci_upper = diff + z_crit * se_unpooled

    # Minimum detectable effect at current sample size (alpha=0.05, power=0.80)
    z_alpha2 = stats.norm.ppf(1 - alpha / 2)
    z_beta = stats.norm.ppf(0.80)
    n_avg = (n_control + n_treatment) / 2
    mde = (z_alpha2 + z_beta) * np.sqrt(2 * p_pool * (1 - p_pool) / n_avg)

    return {
        "p_control": p_c,
        "p_treatment": p_t,
        "diff": diff,
        "z_stat": z_stat,
        "p_value": p_value,
        "ci_lower": ci_lower,
        "ci_upper": ci_upper,
        "is_significant": p_value < alpha,
        "pooled_rate": p_pool,
        "mde": mde,
        "z_crit": z_crit,
        "se_unpooled": se_unpooled,
    }


# ---------------------------------------------------------------------------
# 6. Power analysis
# ---------------------------------------------------------------------------
def compute_achieved_power(
    n_control: int,
    n_treatment: int,
    p_control: float,
    p_treatment: float,
    alpha: float = ALPHA,
) -> float:
    """
    Compute achieved statistical power for the observed effect using the
    non-central normal approximation.
    """
    diff = abs(p_control - p_treatment)
    p_pool = (p_control * n_control + p_treatment * n_treatment) / (n_control + n_treatment)

    se_h0 = np.sqrt(p_pool * (1 - p_pool) * (1 / n_control + 1 / n_treatment))
    se_h1 = np.sqrt(
        p_control * (1 - p_control) / n_control
        + p_treatment * (1 - p_treatment) / n_treatment
    )

    z_crit = stats.norm.ppf(1 - alpha / 2)
    # Non-centrality: how many SE-H1 units separates the critical value from the true effect
    ncp = diff / se_h1
    z_boundary_upper = z_crit * (se_h0 / se_h1) - ncp
    z_boundary_lower = -z_crit * (se_h0 / se_h1) - ncp

    power = 1 - stats.norm.cdf(z_boundary_upper) + stats.norm.cdf(z_boundary_lower)
    return float(np.clip(power, 0.0, 1.0))


# ---------------------------------------------------------------------------
# 7. Business impact
# ---------------------------------------------------------------------------
def compute_business_impact(
    df: pd.DataFrame,
    n_control: int,
    n_treatment: int,
    churned_control: int,
    churned_treatment: int,
) -> dict:
    avg_monthly = df["monthly_charges"].mean()
    customers_saved = churned_control - churned_treatment
    # Scale to same-size groups for fair comparison
    if n_control != n_treatment:
        # adjust saved to a per-1000-customer basis? No: just use raw numbers.
        pass
    revenue_protected = customers_saved * avg_monthly * MONTHS_PER_YEAR
    campaign_cost = n_treatment * COST_PER_CUSTOMER
    net_roi = revenue_protected - campaign_cost
    roi_pct = (net_roi / campaign_cost * 100) if campaign_cost > 0 else 0.0

    return {
        "avg_monthly_charges": avg_monthly,
        "customers_saved": customers_saved,
        "revenue_protected": revenue_protected,
        "campaign_cost": campaign_cost,
        "net_roi": net_roi,
        "roi_pct": roi_pct,
    }


# ---------------------------------------------------------------------------
# 8. Text report
# ---------------------------------------------------------------------------
def build_report(
    n_control: int,
    n_treatment: int,
    baseline_rate: float,
    stat_results: dict,
    power: float,
    impact: dict,
) -> str:
    sig_str = "YES (p < 0.05)" if stat_results["is_significant"] else "NO (p >= 0.05)"
    rec = (
        "DEPLOY: The discount programme shows a statistically significant reduction "
        "in churn with a positive ROI. Recommend rolling out to all Month-to-Month "
        "customers and re-evaluating after 90 days."
        if stat_results["is_significant"] and impact["net_roi"] > 0
        else "DO NOT DEPLOY: The intervention does not show a statistically significant "
        "improvement or is not cost-effective. Investigate alternative retention strategies."
    )

    lines = [
        "=" * 65,
        "  A/B TEST RESULTS — Retention Discount Intervention",
        "=" * 65,
        "",
        "EXPERIMENT SETUP",
        "-" * 40,
        f"  Population        : Month-to-Month customers",
        f"  Control  (N)      : {n_control:,}",
        f"  Treatment (N)     : {n_treatment:,}",
        f"  Baseline churn    : {baseline_rate:.2%}",
        f"  Intervention      : 20% discount for 3 months",
        f"  Treatment effect  : -25% relative churn reduction",
        f"  Random seed       : {RANDOM_SEED}",
        "",
        "STATISTICAL RESULTS",
        "-" * 40,
        f"  Control churn rate    : {stat_results['p_control']:.4f}  ({stat_results['p_control']:.2%})",
        f"  Treatment churn rate  : {stat_results['p_treatment']:.4f}  ({stat_results['p_treatment']:.2%})",
        f"  Absolute difference   : {stat_results['diff']:.4f}  ({stat_results['diff']:.2%})",
        f"  Relative reduction    : {(1 - stat_results['p_treatment'] / stat_results['p_control']):.2%}",
        f"  Z-statistic           : {stat_results['z_stat']:.4f}",
        f"  P-value               : {stat_results['p_value']:.6f}",
        f"  95% CI (diff)         : [{stat_results['ci_lower']:.4f}, {stat_results['ci_upper']:.4f}]",
        f"  Significant (α=0.05)  : {sig_str}",
        f"  Min detectable effect : {stat_results['mde']:.4f}  ({stat_results['mde']:.2%})",
        f"  Achieved power        : {power:.2%}",
        "",
        "BUSINESS IMPACT",
        "-" * 40,
        f"  Avg monthly charges   : ${impact['avg_monthly_charges']:.2f}",
        f"  Customers saved       : {impact['customers_saved']:,}",
        f"  Revenue protected     : ${impact['revenue_protected']:,.2f}  (12-month LTV)",
        f"  Campaign cost         : ${impact['campaign_cost']:,.2f}  (${COST_PER_CUSTOMER}/customer)",
        f"  Net ROI               : ${impact['net_roi']:,.2f}",
        f"  ROI %                 : {impact['roi_pct']:.1f}%",
        "",
        "RECOMMENDATION",
        "-" * 40,
        f"  {rec}",
        "",
        "=" * 65,
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 9. Visualisation
# ---------------------------------------------------------------------------
def build_figure(
    stat_results: dict,
    impact: dict,
    n_control: int,
    n_treatment: int,
    save_path: str,
) -> None:
    """Two-panel figure: churn rate bar chart + business impact chart."""
    plt.style.use("seaborn-v0_8-whitegrid")
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    fig.suptitle(
        "A/B Test: 20% Discount Retention Intervention — Month-to-Month Customers",
        fontsize=13,
        fontweight="bold",
        y=1.01,
    )

    # --- Panel 1: Churn rate comparison with 95% CI error bars ---
    ax1 = axes[0]
    groups = ["Control\n(No Discount)", "Treatment\n(20% Discount)"]
    rates = [stat_results["p_control"], stat_results["p_treatment"]]
    colors = ["#E07B54", "#5B9BD5"]

    # Compute per-group 95% CI half-widths
    p_c, p_t = stat_results["p_control"], stat_results["p_treatment"]
    z_crit = stat_results["z_crit"]
    err_c = z_crit * np.sqrt(p_c * (1 - p_c) / n_control)
    err_t = z_crit * np.sqrt(p_t * (1 - p_t) / n_treatment)
    errors = [err_c, err_t]

    bars = ax1.bar(
        groups,
        [r * 100 for r in rates],
        color=colors,
        width=0.45,
        edgecolor="white",
        linewidth=1.2,
        zorder=3,
    )
    ax1.errorbar(
        x=[0, 1],
        y=[r * 100 for r in rates],
        yerr=[e * 100 for e in errors],
        fmt="none",
        color="black",
        capsize=6,
        capthick=1.5,
        linewidth=1.5,
        zorder=4,
    )

    # Annotate bars
    for bar, rate, err in zip(bars, rates, errors):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            rate * 100 + err * 100 + 0.4,
            f"{rate:.1%}",
            ha="center",
            va="bottom",
            fontsize=11,
            fontweight="bold",
        )

    # Significance annotation
    y_max = max(r * 100 + e * 100 for r, e in zip(rates, errors)) + 2
    sig_label = "* p < 0.05 (significant)" if stat_results["is_significant"] else "n.s. (p >= 0.05)"
    ax1.annotate(
        "",
        xy=(1, y_max),
        xytext=(0, y_max),
        arrowprops=dict(arrowstyle="-", color="black", lw=1.5),
    )
    ax1.text(0.5, y_max + 0.3, sig_label, ha="center", va="bottom", fontsize=10, color="#2c7a2c")

    ax1.set_ylabel("Churn Rate (%)", fontsize=11)
    ax1.set_title("Churn Rate by Group (95% CI)", fontsize=11, pad=10)
    ax1.set_ylim(0, y_max + 3)
    ax1.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.0f%%"))
    ax1.tick_params(axis="x", labelsize=10)

    # --- Panel 2: Business impact (waterfall-style bar chart) ---
    ax2 = axes[1]
    labels = ["Revenue\nProtected", "Campaign\nCost", "Net ROI"]
    values = [impact["revenue_protected"], -impact["campaign_cost"], impact["net_roi"]]
    bar_colors = [
        "#5B9BD5" if v >= 0 else "#E07B54" for v in values
    ]
    # Net ROI gets a highlight
    bar_colors[2] = "#2c7a2c" if impact["net_roi"] >= 0 else "#c0392b"

    x_pos = np.arange(len(labels))
    b2 = ax2.bar(
        x_pos,
        values,
        color=bar_colors,
        width=0.5,
        edgecolor="white",
        linewidth=1.2,
        zorder=3,
    )

    # Annotate values
    for bar, val in zip(b2, values):
        v_abs = abs(val)
        label = f"${v_abs:,.0f}" if v_abs < 1_000_000 else f"${v_abs/1_000:.0f}K"
        y_offset = 200 if val >= 0 else -1200
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + y_offset,
            label,
            ha="center",
            va="bottom" if val >= 0 else "top",
            fontsize=10,
            fontweight="bold",
            color="white" if abs(val) > 500 else "black",
        )

    ax2.axhline(0, color="black", linewidth=0.8, zorder=2)
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(labels, fontsize=10)
    ax2.set_ylabel("Amount (USD)", fontsize=11)
    ax2.set_title("Business Impact", fontsize=11, pad=10)
    ax2.yaxis.set_major_formatter(
        mticker.FuncFormatter(lambda x, _: f"${x/1_000:.0f}K" if abs(x) >= 1000 else f"${x:.0f}")
    )

    # Add ROI % annotation
    ax2.text(
        0.98,
        0.97,
        f"ROI: {impact['roi_pct']:.0f}%",
        transform=ax2.transAxes,
        ha="right",
        va="top",
        fontsize=11,
        fontweight="bold",
        color="#2c7a2c" if impact["net_roi"] >= 0 else "#c0392b",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="lightgrey"),
    )

    plt.tight_layout()
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    # Ensure output directories exist
    os.makedirs(REPORT_DIR, exist_ok=True)
    os.makedirs(FIGURES_DIR, exist_ok=True)

    # 1. Load data
    df = load_data(DATA_PATH)
    print(f"[INFO] Loaded {len(df):,} customers from data.")

    # 2. Experiment population
    pop = get_experiment_population(df)
    baseline_rate = pop["churn"].mean()
    print(f"[INFO] Month-to-Month population: {len(pop):,} customers  |  baseline churn: {baseline_rate:.2%}")

    # 3. A/B assignment
    pop = assign_ab_groups(pop, seed=RANDOM_SEED)
    n_control = (pop["group"] == "control").sum()
    n_treatment = (pop["group"] == "treatment").sum()
    print(f"[INFO] Control: {n_control:,}  |  Treatment: {n_treatment:,}")

    # 4. Simulate treatment effect
    pop = simulate_treatment_effect(pop, seed=RANDOM_SEED)

    # Derive group-level outcomes
    ctrl = pop[pop["group"] == "control"]
    trt = pop[pop["group"] == "treatment"]
    churned_control = int(ctrl["churn_simulated"].sum())
    churned_treatment = int(trt["churn_simulated"].sum())

    # 5. Statistical test
    stat_results = two_proportion_z_test(
        n_control=n_control,
        n_treatment=n_treatment,
        churned_control=churned_control,
        churned_treatment=churned_treatment,
        alpha=ALPHA,
    )

    # 6. Power analysis
    power = compute_achieved_power(
        n_control=n_control,
        n_treatment=n_treatment,
        p_control=stat_results["p_control"],
        p_treatment=stat_results["p_treatment"],
        alpha=ALPHA,
    )

    # 7. Business impact
    impact = compute_business_impact(
        df=pop,
        n_control=n_control,
        n_treatment=n_treatment,
        churned_control=churned_control,
        churned_treatment=churned_treatment,
    )

    # 8. Text report
    report_text = build_report(
        n_control=n_control,
        n_treatment=n_treatment,
        baseline_rate=baseline_rate,
        stat_results=stat_results,
        power=power,
        impact=impact,
    )
    with open(REPORT_PATH, "w") as fh:
        fh.write(report_text)
    print(f"\n{report_text}")
    print(f"[INFO] Report written to  : {REPORT_PATH}")

    # 9. Visualisation
    build_figure(
        stat_results=stat_results,
        impact=impact,
        n_control=n_control,
        n_treatment=n_treatment,
        save_path=FIGURE_PATH,
    )
    print(f"[INFO] Figure written to  : {FIGURE_PATH}")


if __name__ == "__main__":
    main()
