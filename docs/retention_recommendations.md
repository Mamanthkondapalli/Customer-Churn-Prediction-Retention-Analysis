# Retention Recommendations (data-backed)

**Model:** Logistic Regression **86.3% accuracy / 0.885 ROC-AUC**; Random Forest 85.6% / 0.871.
**Overall churn:** 18.8%.

## Top churn drivers (RF feature importance)
| Rank | Driver | Importance | Direction |
|------|--------|-----------|-----------|
| 1 | Low **tenure** | 0.27 | new customers churn most |
| 2 | **Month-to-month** contract | 0.14 | ↑ churn |
| 3 | **total_charges** / **monthly_charges** | 0.21 (comb.) | high bill ↑ churn |
| 4 | **support_calls** | 0.05 | service friction ↑ churn |
| 5 | **Two-year** contract | 0.05 | strongly protective |

## Churn by segment
| Contract | Customers | Churn rate | High-risk |
|----------|-----------|-----------|-----------|
| Month-to-month | 5,452 | **28.4%** | 699 |
| One year | 2,606 | 9.6% | 0 |
| Two year | 1,942 | **4.2%** | 0 |

## Recommendations
1. **Migrate month-to-month → annual** with a discount: the single biggest lever (28.4% → ~10% churn). Target the 699 high-risk flagged customers first.
2. **First-90-day onboarding program** — tenure is the #1 driver; new customers are the most fragile.
3. **Proactive outreach after 3+ support calls** — service friction predicts churn; close the loop fast.
4. **Bill-shock intervention** for high monthly charges — offer right-sized plans / loyalty credits.
5. **Push add-on adoption** — more add-on services lowers churn (stickiness); bundle 1–2 free for at-risk users.
6. **Move customers off electronic-check** — a churn-correlated payment path; incentivize auto-pay (card/bank).
7. **Win-back campaign** driven by `reports/high_risk_segments.csv` + per-customer `churn_proba` from the pipeline.

**Revenue framing:** month-to-month carries the most monthly revenue-at-risk (SQL `Q9`); converting even 10% of its high-risk cohort to annual materially cuts churn-driven revenue loss.
