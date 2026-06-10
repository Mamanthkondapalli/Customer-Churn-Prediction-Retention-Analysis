# %% [markdown]
# # Customer Churn — EDA & Modelling (notebook view)
# Companion notebook to `src/churn_pipeline.py`. The pipeline is the source of
# truth; this notebook is for interactive EDA + narrative.
# COPILOT: expand each `# %%` cell from its spec comment.

# %%
# SETUP: import pandas, numpy, matplotlib, seaborn; read data/customers.csv.

# %% [markdown]
# ## 1. EDA — churn distribution & correlations
# %%
# Plot churn balance; churn rate by contract_type, payment_method, tenure band;
# correlation heatmap of numeric features vs churn. Save figs to reports/figures/.

# %% [markdown]
# ## 2. Feature engineering
# %%
# Mirror src/churn_pipeline.py: charges_per_month_tenure, high_support(>=3),
# new_customer(tenure<=6). One-hot the 3 categoricals.

# %% [markdown]
# ## 3. Train/test split + models
# %%
# Stratified 75/25 split. Fit LogisticRegression and RandomForest in a
# ColumnTransformer+Pipeline (StandardScaler num, OneHot cat).

# %% [markdown]
# ## 4. Evaluation
# %%
# Report accuracy (expect 80%+), ROC-AUC, precision/recall/F1, confusion matrix,
# ROC curve overlay. Save reports/figures/roc.png.

# %% [markdown]
# ## 5. Feature importance & interpretation
# %%
# RF feature_importances_ + LogReg coefficients -> rank churn drivers.
# Expected top drivers: short tenure, month-to-month, support_calls,
# electronic-check, fiber, low add-ons.

# %% [markdown]
# ## 6. High-risk segmentation & retention actions
# %%
# Score all customers; band Low/Medium/High; cross-tab risk vs contract/tenure.
# Export reports/high_risk_segments.csv. Summarise retention recommendations.
