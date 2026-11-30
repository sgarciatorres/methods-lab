"""
imbalanced_prediction_demo.py

A PRACTITIONER'S GUIDE TO PREDICTING A RARE OUTCOME
---------------------------------------------------
The task. A school survey asks every student whether they carried a
weapon on school property in the past 30 days. It is a sensitive
question: about a third of students skip it, and of those who answer,
about 3% say yes. We want the SHARE of yes answers in each
school x grade x gender cell, because that share -- the exposure of a
student to weapon-carrying peers -- is the regressor in a second stage.
A cell's share computed only from the students who answered is biased,
so the gaps have to be filled in.

Note what that makes this problem. We never need to be right about any
individual student. We need the cell averages to be right.

The script does two things:

  PART 1  builds the pipeline end to end -- impute, handle the imbalance,
          choose a threshold, validate at the cell level.
  PART 2  runs the experiments that justify each of those choices, so the
          recommendations are measured here rather than asserted.

The headline finding of Part 2, stated up front so nothing is oversold:
oversampling does not make the model better at telling who is positive.
It makes the model less reluctant to say so. That shows up as a large
gain in recall at a fixed 0.5 cutoff and no gain -- a small loss, in fact
-- in ranking quality. If what you need is a rate rather than a watchlist,
set the threshold directly instead.

THE DATA IS SIMULATED AND EXPLICITLY LABELLED. Features are named for the
role they play, so nothing here depends on taking the author's word for
which variables matter:

    sig_01 .. sig_04        define the three regions the positive class
                            sits in. Strong and interactive: being near a
                            region raises the odds by a factor of ~8,000.
    sig_05 .. sig_20        moderate linear predictors
    sig_21 .. sig_50        weak linear predictors
    noise_001 .. noise_100  pure noise, independent of everything

So 50 of the 153 features carry signal and 100 carry none. Any feature
whose name starts with `noise_` is a standard normal draw with no
relationship to the outcome at all; the model has to work that out.

Run:  python imbalanced_prediction_demo.py   (a few minutes)
Deps: numpy, pandas, scikit-learn, xgboost, imbalanced-learn.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from imblearn.over_sampling import SMOTE, SMOTENC
from imblearn.pipeline import Pipeline as ImbPipeline
from sklearn.experimental import enable_iterative_imputer  # noqa: F401
from sklearn.impute import IterativeImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import (average_precision_score, brier_score_loss,
                             confusion_matrix, precision_recall_fscore_support,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import (RandomizedSearchCV, StratifiedKFold,
                                     cross_val_predict, train_test_split)
from sklearn.preprocessing import FunctionTransformer

RANDOM_STATE = 42
OUT = Path(__file__).resolve().parent.parent / "results"

# numpy 2 on macOS/Accelerate emits spurious overflow warnings from BLAS
# matmul, including from inside scikit-learn. Results are finite and are
# checked with np.isfinite after imputation.
np.seterr(over="ignore", divide="ignore", invalid="ignore")

CFG = dict(
    # --- scale ---------------------------------------------------------
    n_schools=80,
    grades=(7, 8, 9, 10, 11, 12),
    target_n=100_000,         # total students, spread over schools of
    school_size_sd=0.45,      # unequal size (lognormal, so a few large
                              # schools and a long tail of small ones)
    unanswered_share=0.35,    # skip the sensitive question

    # --- the outcome ---------------------------------------------------
    prevalence=0.03,          # share of "yes" among respondents
    n_prototypes=3,           # compact regions the positive class sits in
    # proto_dims matters more than it looks: a region of fixed width
    # occupies exponentially less of the space as the dimension grows, so
    # pushing this up quietly destroys the signal. 4 keeps the problem
    # hard but learnable.
    proto_dims=4,             # how many signal features define those regions
    proto_scale=0.75,         # their width
    proto_strength=9.0,       # how sharply they raise the risk

    # --- the feature space, stated explicitly --------------------------
    n_signal=50,              # sig_01..sig_50 carry signal
    n_mid=16,                 # of those, how many are MODERATE predictors
    n_noise=100,              # noise_001..noise_100 carry none
    missing_rate=0.12,

    # --- fitting -------------------------------------------------------
    n_iter=15,                # randomised-search draws per arm
    cv_folds=5,
    min_cell_n=35,
)

CAT_COLS = ["school", "grade"]
TARGET = "y"
ID_COL = "id"


# =====================================================================
#  Simulated survey
# =====================================================================
def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def calibrate_intercept(linpred: np.ndarray, target: float) -> float:
    """Shift the intercept until the mean fitted probability equals the
    target prevalence, so the simulation hits the rate it claims."""
    lo, hi = -25.0, 25.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if sigmoid(linpred + mid).mean() > target:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def simulate(cfg: dict, seed: int = RANDOM_STATE):
    """Students nested in school x grade x gender cells.

    Schools differ in size: a lognormal multiplier gives a few large
    schools and a long tail of small ones, so some cells end up below
    the size at which a cell rate means anything. That is realistic and
    it is why `min_cell_n` exists further down.

    Positive-class structure, in full:
      * `n_prototypes` centres sit in the subspace spanned by
        sig_01..sig_{proto_dims}. Being near a centre raises the log-odds
        by up to `proto_strength`. These features clearly predict the
        outcome, and they do it interactively -- no single one of them
        is enough on its own, which is why a linear model struggles here
        and a tree ensemble does not.
      * sig_{proto_dims+1}..sig_{n_mid+proto_dims} enter linearly with
        moderate coefficients.
      * the remaining sig_ features enter linearly with small ones.
      * noise_001..noise_{n_noise} enter nowhere.
      * a school/grade/gender shift makes cell rates genuinely vary,
        which is what the second stage exploits.
    """
    rng = np.random.default_rng(seed)
    grades = cfg["grades"]
    n_cells = cfg["n_schools"] * len(grades) * 2
    mean_cell = cfg["target_n"] / n_cells

    # school sizes: lognormal, rescaled so the expected total is target_n
    size_mult = rng.lognormal(0.0, cfg["school_size_sd"], cfg["n_schools"])
    size_mult *= cfg["n_schools"] / size_mult.sum()
    school_fx = rng.normal(0, 0.55, cfg["n_schools"])
    grade_slope = rng.normal(0, 0.18, cfg["n_schools"])

    rows = []
    for s_ in range(cfg["n_schools"]):
        for g in grades:
            for female in (0, 1):
                n_ = rng.poisson(mean_cell * size_mult[s_])
                if n_ == 0:
                    continue
                rows.append(pd.DataFrame({
                    "school": s_, "grade": g, "female": female,
                    "cell_fx": school_fx[s_] + grade_slope[s_] * (g - 9.5) - 0.45 * female,
                    "_": np.arange(n_),
                }))
    df = pd.concat(rows, ignore_index=True).drop(columns="_")
    n = len(df)

    k_sig, k_noise = cfg["n_signal"], cfg["n_noise"]
    pdim, n_mid = cfg["proto_dims"], cfg["n_mid"]
    S = rng.normal(size=(n, k_sig))

    centres = rng.normal(size=(cfg["n_prototypes"], pdim))
    centres /= np.linalg.norm(centres, axis=1, keepdims=True)
    centres *= 1.7
    d2 = np.stack([((S[:, :pdim] - c) ** 2).sum(axis=1) for c in centres])
    proximity = np.exp(-d2 / (2 * cfg["proto_scale"] ** 2)).max(axis=0)

    lo, hi = pdim, pdim + n_mid
    w_mid = np.linspace(0.42, -0.28, n_mid)
    w_weak = np.linspace(0.14, -0.08, k_sig - hi)
    linear = (np.einsum("ij,j->i", S[:, lo:hi], w_mid)
              + np.einsum("ij,j->i", S[:, hi:], w_weak))

    lin = cfg["proto_strength"] * proximity + linear + df["cell_fx"].to_numpy()
    lin = lin + calibrate_intercept(lin, cfg["prevalence"])
    p_true = sigmoid(lin)
    y_true = (rng.random(n) < p_true).astype(int)

    feat = {f"sig_{i + 1:02d}": S[:, i] for i in range(k_sig)}
    feat.update({f"noise_{j + 1:03d}": rng.normal(size=n) for j in range(k_noise)})
    df = pd.concat([df.drop(columns="cell_fx"), pd.DataFrame(feat)], axis=1)
    df["y_true"] = y_true
    df["p_true"] = p_true          # kept for anyone who wants the ceiling

    # Item non-response, and NOT at a uniform rate. In a real questionnaire
    # the core items are answered by almost everyone and the long tail is
    # not, so the rate rises across the block. This matters more than it
    # looks: if the four features that define the positive regions each
    # went missing at the average rate, over half of all students would be
    # missing at least one of them, the interaction that identifies the
    # positive class would be unrecoverable for those students, and the
    # demo would be measuring my imputation rather than the method.
    feat_cols = [c for c in df.columns if c.startswith(("sig_", "noise_"))]
    if cfg["missing_rate"] > 0:
        tier = np.concatenate([
            np.full(pdim, 0.35),            # core items, well answered
            np.full(n_mid, 0.70),
            np.full(k_sig - hi, 1.20),
            np.full(k_noise, 1.30),         # tail items, poorly answered
        ]) * cfg["missing_rate"]
        tilt = 0.5 + (df["sig_01"] > 0).to_numpy()      # and MAR, not MCAR
        for c, rate in zip(feat_cols, tier):
            df.loc[rng.random(n) < rate * tilt, c] = np.nan

    # who answered: depends on observables, not on y given them
    p_ans = sigmoid(0.6 - 0.25 * df["sig_02"].fillna(0) - 0.4 * df["female"])
    p_ans = p_ans * (1 - cfg["unanswered_share"]) / p_ans.mean()
    df["answered"] = (rng.random(n) < np.clip(p_ans, 0.02, 0.98)).astype(int)
    df[TARGET] = np.where(df["answered"] == 1, df["y_true"], np.nan)
    df[ID_COL] = np.arange(n)

    sizes = df.groupby("school").size()
    meta = dict(
        n=int(n), n_answered=int(df["answered"].sum()),
        prevalence=float(df.loc[df.answered == 1, TARGET].mean()),
        imbalance_ratio=float((1 - y_true.mean()) / y_true.mean()),
        n_positives_answered=int(df.loc[df.answered == 1, TARGET].sum()),
        n_schools=int(cfg["n_schools"]),
        school_min=int(sizes.min()), school_max=int(sizes.max()),
        school_median=int(sizes.median()),
        missing_region=float(df[feat_cols[:pdim]].isna().to_numpy().mean()),
        missing_overall=float(df[feat_cols].isna().to_numpy().mean()),
        any_region_missing=float(df[feat_cols[:pdim]].isna().any(axis=1).mean()),
        n_signal=k_sig, n_noise=k_noise, n_region_features=pdim,
        n_mid=int(n_mid), n_weak=int(k_sig - hi),
        n_features=len(feat_cols) + 3,
        noise_share=float(k_noise / (k_noise + k_sig + 3)),
    )
    return df, meta


def build_matrix(df_obs: pd.DataFrame):
    drop = [TARGET, ID_COL, "y_true", "p_true", "answered"]
    X = df_obs.drop(columns=[c for c in drop if c in df_obs.columns])
    y = df_obs[TARGET].astype(int)
    cat_used = [c for c in CAT_COLS if c in X.columns]
    num_cols = [c for c in X.columns if c not in cat_used]
    return X, y, cat_used, num_cols


# =====================================================================
#  Model plumbing
# =====================================================================
PARAM_DIST = {
    "xgb__n_estimators": [300, 600],
    "xgb__max_depth": [4, 6],
    "xgb__learning_rate": [0.05, 0.1],
    "xgb__min_child_weight": [1, 5],
    "xgb__subsample": [0.8, 1.0],
    "xgb__colsample_bytree": [0.4, 0.7],
    "xgb__reg_lambda": [1.0, 5.0],
}

# How much to oversample is a hyperparameter, not a setting. "Balance the
# classes" is one value of it and is rarely the best: driving a 3% class
# to 50% replaces most of the training set with interpolated points.
SMOTE_GRID = {"smote__sampling_strategy": [0.1, 0.2, 0.35, 0.6, 1.0]}

# Fixed settings for the Part 2 experiments, so the arms differ in how
# they treat the imbalance and in nothing else.
FIXED_XGB = dict(n_estimators=400, max_depth=5, learning_rate=0.08,
                 min_child_weight=2, subsample=0.8, colsample_bytree=0.6)

FEATURE_COLS: list[str] = []
CAT_USED: list[str] = []


def cast_cats(X_in):
    """Hand school and grade to XGBoost as unordered categoricals.
    Module-level on purpose: a saved pipeline refers to it by name."""
    out = (X_in.copy() if isinstance(X_in, pd.DataFrame)
           else pd.DataFrame(X_in, columns=FEATURE_COLS))
    for c in CAT_USED:
        out[c] = out[c].astype("int64").astype("category")
    return out


def make_xgb(**kw):
    return xgb.XGBClassifier(random_state=RANDOM_STATE, n_jobs=1,
                             eval_metric="logloss", enable_categorical=True,
                             tree_method="hist", **kw)


def search(pipe, X, y, cv, n_iter, extra=None):
    s = RandomizedSearchCV(pipe, dict(PARAM_DIST, **(extra or {})), n_iter=n_iter,
                           cv=cv, scoring="average_precision",
                           random_state=RANDOM_STATE, n_jobs=-1, refit=True)
    s.fit(X, y)
    return s


# =====================================================================
#  Threshold
# =====================================================================
#  The second stage consumes a rate, so the threshold is chosen to
#  reproduce the rate: the (1 - prevalence) quantile of the predicted
#  probabilities. It has to come from out-of-fold probabilities. In-sample
#  probabilities are overfitted -- pushed towards 0 and 1 -- so their
#  quantile sits in the wrong place.

def prevalence_threshold(prob: np.ndarray, prevalence: float) -> float:
    return float(np.quantile(prob, 1 - prevalence))


# =====================================================================
#  Cell-level validation against a noise ceiling
# =====================================================================
#  A rate computed from a few dozen students is itself mostly noise, so
#  even a perfect model would not correlate at 1 with it. The ceiling is
#  simulated: draw two independent binomial realisations per cell from
#  that cell's actual rate and correlate them.

def noise_ceiling(n: np.ndarray, rate: np.ndarray, reps=400, seed=0) -> float:
    rng = np.random.default_rng(seed)
    out = [np.corrcoef(rng.binomial(n, rate) / n, rng.binomial(n, rate) / n)[0, 1]
           for _ in range(reps)]
    return float(np.mean(out))


def weighted_corr(x, y, w):
    mx, my = np.average(x, weights=w), np.average(y, weights=w)
    cov = np.average((x - mx) * (y - my), weights=w)
    return float(cov / np.sqrt(np.average((x - mx) ** 2, weights=w)
                               * np.average((y - my) ** 2, weights=w)))


def _hist(prob, y, nbins=30):
    edges = np.linspace(0, float(max(prob.max(), 0.6)), nbins + 1)
    return dict(bins=edges.tolist(),
                neg=np.histogram(prob[y == 0], bins=edges, density=True)[0].tolist(),
                pos=np.histogram(prob[y == 1], bins=edges, density=True)[0].tolist())


# =====================================================================
#  PART 2 experiments
# =====================================================================
#  Four ways of handling the imbalance, scored two ways. Reporting both
#  metrics is the point, because they disagree, and the disagreement is
#  the whole lesson:
#
#    PR-AUC      threshold-free. Does the model RANK students better?
#    recall@0.5  how many positives clear the default cutoff. Rises
#                whenever predicted probabilities are inflated, whether
#                or not the ranking improved.

def arm_pipelines(y, cat_idx):
    spw = float((y == 0).sum() / (y == 1).sum())
    cast = ("cast", FunctionTransformer(cast_cats, validate=False))
    return {
        "nothing": [cast, ("xgb", make_xgb(**FIXED_XGB))],
        "class weighting": [cast, ("xgb", make_xgb(scale_pos_weight=spw, **FIXED_XGB))],
        "SMOTE, ratio 0.3": [
            ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                              sampling_strategy=0.3, random_state=RANDOM_STATE)),
            cast, ("xgb", make_xgb(**FIXED_XGB))],
        "SMOTE, balanced": [
            ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                              sampling_strategy=1.0, random_state=RANDOM_STATE)),
            cast, ("xgb", make_xgb(**FIXED_XGB))],
    }


def compare_arms(X, y, cat_idx, seed=RANDOM_STATE):
    cv = StratifiedKFold(5, shuffle=True, random_state=seed)
    rows = []
    for name, steps in arm_pipelines(y, cat_idx).items():
        p = cross_val_predict(ImbPipeline(steps), X, y, cv=cv,
                              method="predict_proba", n_jobs=-1)[:, 1]
        yh = (p >= 0.5).astype(int)
        rows.append(dict(
            arm=name,
            pr_auc=float(average_precision_score(y, p)),
            roc_auc=float(roc_auc_score(y, p)),
            recall_half=float(recall_score(y, yh)),
            precision_half=float(precision_score(y, yh, zero_division=0)),
            flagged=float(yh.mean()),
        ))
        r = rows[-1]
        print(f"  {name:<18} PR-AUC {r['pr_auc']:.4f} | recall@.5 {r['recall_half']:.3f}"
              f" | precision@.5 {r['precision_half']:.3f} | flagged {r['flagged']:.4f}")
    return rows


def rarity_sweep(cfg, levels=(0.030, 0.020, 0.010), seed=RANDOM_STATE):
    """How rare is too rare?

    Push the prevalence down at a FIXED sample size and three metrics
    tell three different stories:

      PR-AUC   falls, and it has to: its own no-skill floor is the
               prevalence, so the whole scale moves down with it.
      ROC-AUC  barely moves. The model ranks students just as well.
      lift     RISES. The flagged group is more concentrated than before,
               relative to a base rate that is now smaller.

    So "the model got worse" is the wrong reading of a falling PR-AUC
    here. What got worse is the problem: at 1% a larger share of the
    positives are low-risk students who happened to say yes, and no
    model can find those. Which metric you quote should depend on what
    you are going to do with the predictions.

    The SMOTE comparison runs at each level too, because the question
    "does oversampling help once the class is really rare?" is exactly
    the case people reach for it.
    """
    out = []
    for prev in levels:
        c = dict(cfg)
        c.update(prevalence=prev, missing_rate=0.0)
        df, _ = simulate(c, seed)
        obs = df[df[TARGET].notna()].copy()
        X, y, cat, num = build_matrix(obs)
        X = X[num]                       # numeric only, no imputation needed
        cv = StratifiedKFold(5, shuffle=True, random_state=seed)
        spw = float((y == 0).sum() / (y == 1).sum())
        res, roc = {}, {}
        for name, steps in (
            ("weighted", [("m", make_xgb(scale_pos_weight=spw, **FIXED_XGB))]),
            ("smote", [("s", SMOTE(sampling_strategy=0.3, k_neighbors=5,
                                   random_state=RANDOM_STATE)),
                       ("m", make_xgb(**FIXED_XGB))]),
        ):
            pr = cross_val_predict(ImbPipeline(steps), X, y, cv=cv,
                                   method="predict_proba", n_jobs=-1)[:, 1]
            res[name] = float(average_precision_score(y, pr))
            roc[name] = float(roc_auc_score(y, pr))
            if name == "weighted":
                prob_w = pr

        # precision in the top (prevalence x n) students, over the base rate
        base = float(y.mean())
        k = int(round(base * len(y)))
        top = np.argsort(-prob_w)[:k]
        precision = float(y.to_numpy()[top].mean())

        out.append(dict(prevalence=base, n=int(len(y)), n_positive=int(y.sum()),
                        weighted=res["weighted"], smote=res["smote"],
                        ratio=res["smote"] / res["weighted"],
                        roc_auc=roc["weighted"], precision=precision,
                        lift=precision / base))
        o = out[-1]
        print(f"  prevalence {o['prevalence']:.4f}  positives {o['n_positive']:>5}  |  "
              f"PR-AUC {o['weighted']:.4f}  ROC {o['roc_auc']:.4f}  "
              f"lift {o['lift']:.1f}x  |  SMOTE {o['smote']:.4f} "
              f"({o['ratio']:.2f}x)")
    return out


# =====================================================================
#  Run
# =====================================================================
def main() -> dict:
    global FEATURE_COLS, CAT_USED
    t0 = time.time()

    df, meta = simulate(CFG)
    print(f"simulated {meta['n']:,} students in {meta['n_schools']} schools "
          f"of {meta['school_min']:,}-{meta['school_max']:,} students "
          f"(median {meta['school_median']:,}), grades 7-12")
    print(f"  {meta['n_answered']:,} answered the question; "
          f"{meta['n_positives_answered']} said yes "
          f"({meta['prevalence']:.4f}, about 1 in {meta['imbalance_ratio']:.0f})")
    print(f"  features: {meta['n_signal']} with signal "
          f"({meta['n_region_features']} defining the regions, {meta['n_mid']} moderate, "
          f"{meta['n_weak']} weak), {meta['n_noise']} pure noise, "
          f"plus school, grade and gender = {meta['n_features']} in all")

    df_obs = df[df[TARGET].notna()].copy()
    X, y, CAT_USED, num_cols = build_matrix(df_obs)
    prevalence = float(y.mean())

    # --- imputation: features only, target excluded --------------------
    imputer = IterativeImputer(estimator=Ridge(alpha=1.0), max_iter=10,
                               min_value=X[num_cols].min().to_numpy(),
                               max_value=X[num_cols].max().to_numpy(),
                               random_state=RANDOM_STATE)
    X_num = pd.DataFrame(imputer.fit_transform(X[num_cols]),
                         columns=num_cols, index=X.index)
    X_imp = X_num.join(X[CAT_USED].astype("int64"))
    assert np.isfinite(X_imp.to_numpy(dtype=float)).all(), "imputation gave non-finite values"
    FEATURE_COLS = X_imp.columns.tolist()
    cat_idx = [FEATURE_COLS.index(c) for c in CAT_USED]

    X_tr, X_te, y_tr, y_te = train_test_split(
        X_imp, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE)
    print(f"train {len(X_tr):,} ({int(y_tr.sum())} positive) | "
          f"test {len(X_te):,} ({int(y_te.sum())} positive)")

    cv = StratifiedKFold(n_splits=CFG["cv_folds"], shuffle=True,
                         random_state=RANDOM_STATE)

    # ---------------- PART 1: the shipped pipeline ---------------------
    print("\nPART 1 -- the pipeline")
    print("arm A: SMOTENC inside the folds, then XGBoost ...")
    s_a = search(ImbPipeline([
        ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                          random_state=RANDOM_STATE)),
        ("cast", FunctionTransformer(cast_cats, validate=False)),
        ("xgb", make_xgb()),
    ]), X_tr, y_tr, cv, CFG["n_iter"], extra=SMOTE_GRID)
    print(f"  chosen oversampling ratio: "
          f"{s_a.best_params_['smote__sampling_strategy']} "
          f"(1.0 would mean a fully balanced training set)")

    print("arm B: class weighting, no resampling ...")
    spw = float((y_tr == 0).sum() / (y_tr == 1).sum())
    s_b = search(ImbPipeline([
        ("cast", FunctionTransformer(cast_cats, validate=False)),
        ("xgb", make_xgb(scale_pos_weight=spw)),
    ]), X_tr, y_tr, cv, CFG["n_iter"])

    arms = {}
    for name, s in (("smotenc", s_a), ("weighted", s_b)):
        p_te = s.best_estimator_.predict_proba(X_te)[:, 1]
        arms[name] = dict(
            cv_pr_auc=float(s.best_score_),
            test_pr_auc=float(average_precision_score(y_te, p_te)),
            test_roc_auc=float(roc_auc_score(y_te, p_te)),
            brier=float(brier_score_loss(y_te, p_te)),
            mean_prob=float(p_te.mean()),
            best_params={k.replace("xgb__", "").replace("smote__", ""): v
                         for k, v in s.best_params_.items()},
        )
        print(f"  {name:9s} CV PR-AUC {s.best_score_:.4f} | "
              f"test PR-AUC {arms[name]['test_pr_auc']:.4f} | "
              f"ROC-AUC {arms[name]['test_roc_auc']:.4f}")

    arms["baseline"] = dict(cv_pr_auc=prevalence, test_pr_auc=float(y_te.mean()),
                            test_roc_auc=0.5,
                            brier=float(y_te.mean() * (1 - y_te.mean())),
                            mean_prob=float(y_te.mean()), best_params={})

    best_name = max(("smotenc", "weighted"), key=lambda k: arms[k]["cv_pr_auc"])
    best = {"smotenc": s_a, "weighted": s_b}[best_name].best_estimator_
    lift = arms[best_name]["test_pr_auc"] / arms["baseline"]["test_pr_auc"]
    print(f"  selected on CV: {best_name}  ({lift:.0f}x the no-skill PR-AUC of "
          f"{arms['baseline']['test_pr_auc']:.3f})")

    # --- threshold -----------------------------------------------------
    prob_te = best.predict_proba(X_te)[:, 1]
    oof = cross_val_predict(best, X_tr, y_tr, cv=cv,
                            method="predict_proba", n_jobs=-1)[:, 1]
    thr = prevalence_threshold(oof, prevalence)
    thr_insample = prevalence_threshold(best.predict_proba(X_tr)[:, 1], prevalence)
    pred_te = (prob_te >= thr).astype(int)
    pred_half = (prob_te >= 0.5).astype(int)
    pr, rc, f1, _ = precision_recall_fscore_support(y_te, pred_te, average="binary",
                                                    zero_division=0)
    pr5, rc5, f15, _ = precision_recall_fscore_support(y_te, pred_half, average="binary",
                                                       zero_division=0)
    print(f"  threshold out-of-fold {thr:.4f} -> flags {pred_te.mean():.4f} "
          f"(target {y_te.mean():.4f});  in-sample would be {thr_insample:.4f}")
    print(f"  precision {pr:.3f} recall {rc:.3f} "
          f"(lift over chance {pr / prevalence:.1f}x)")

    # --- cell-level validation ----------------------------------------
    cells = pd.concat([
        pd.DataFrame({"school": df_obs.loc[X_tr.index, "school"].values,
                      "grade": df_obs.loc[X_tr.index, "grade"].values,
                      "female": df_obs.loc[X_tr.index, "female"].values,
                      "actual": y_tr.values, "prob": oof}),
        pd.DataFrame({"school": df_obs.loc[X_te.index, "school"].values,
                      "grade": df_obs.loc[X_te.index, "grade"].values,
                      "female": df_obs.loc[X_te.index, "female"].values,
                      "actual": y_te.values, "prob": prob_te}),
    ])
    cells["flag"] = (cells["prob"] >= thr).astype(int)
    cell = (cells.groupby(["school", "grade", "female"])
            .agg(n=("actual", "size"), actual_rate=("actual", "mean"),
                 pred_rate=("flag", "mean")))
    cell = cell[cell["n"] >= CFG["min_cell_n"]].reset_index()
    corr_u = float(np.corrcoef(cell["actual_rate"], cell["pred_rate"])[0, 1])
    corr_w = weighted_corr(cell["actual_rate"].to_numpy(),
                           cell["pred_rate"].to_numpy(), cell["n"].to_numpy())
    ceiling = noise_ceiling(cell["n"].to_numpy(), cell["actual_rate"].to_numpy())
    print(f"  cells (n >= {CFG['min_cell_n']}): {len(cell)}; correlation {corr_u:.3f}; "
          f"noise ceiling {ceiling:.3f} -> {corr_u / ceiling:.0%} of attainable")

    # --- the students who never answered -------------------------------
    df_mis = df[df[TARGET].isna()].copy()
    X_new, _, _, _ = build_matrix(df_mis.assign(**{TARGET: 0}))
    X_new = X_new[X.columns]
    X_new_p = pd.DataFrame(imputer.transform(X_new[num_cols]),
                           columns=num_cols, index=X_new.index
                           ).join(X_new[CAT_USED].astype("int64"))
    prob_new = best.predict_proba(X_new_p)[:, 1]
    flag_new = (prob_new >= thr).astype(int)
    print(f"  non-respondents ({len(df_mis):,}): predicted rate {flag_new.mean():.4f}, "
          f"true rate {df_mis['y_true'].mean():.4f}")

    top = (pd.DataFrame({"feature": FEATURE_COLS,
                         "importance": best.named_steps["xgb"].feature_importances_})
           .sort_values("importance", ascending=False).head(15))
    top["role"] = np.where(
        top["feature"].str.startswith("sig_"), "signal",
        np.where(top["feature"].str.startswith("noise_"), "noise", "cell identifier"))
    hit = float((top["role"] != "noise").mean())
    print(f"  top-15 features: {hit:.0%} signal or cell identifiers, "
          f"{1 - hit:.0%} noise, against a feature space that is "
          f"{meta['noise_share']:.0%} noise")

    # ---------------- PART 2: the experiments --------------------------
    print("\nPART 2 -- what the recommendations rest on")
    print("four ways of handling the imbalance, same learner, same folds:")
    arm_rows = compare_arms(X_tr, y_tr, cat_idx)
    print("how rare is too rare? (prevalence down, sample size fixed)")
    sweep = rarity_sweep(CFG)

    res = dict(
        config=CFG, meta=meta, prevalence=prevalence,
        n_train=int(len(X_tr)), n_test=int(len(X_te)),
        n_pos_train=int(y_tr.sum()), n_pos_test=int(y_te.sum()),
        arms=arms, selected=best_name, lift_over_baseline=lift,
        smote_ratio=s_a.best_params_["smote__sampling_strategy"],
        threshold=dict(oof=thr, in_sample=thr_insample,
                       positive_rate=float(pred_te.mean()),
                       target_rate=float(y_te.mean()),
                       precision=float(pr), recall=float(rc), f1=float(f1),
                       lift=float(pr / prevalence),
                       precision_half=float(pr5), recall_half=float(rc5), f1_half=float(f15),
                       confusion=confusion_matrix(y_te, pred_te).tolist(),
                       confusion_half=confusion_matrix(y_te, pred_half).tolist()),
        prob_hist=_hist(prob_te, y_te.values),
        cells=dict(n=cell["n"].tolist(),
                   actual=cell["actual_rate"].round(5).tolist(),
                   predicted=cell["pred_rate"].round(5).tolist(),
                   corr=corr_u, corr_weighted=corr_w, noise_ceiling=ceiling,
                   share_of_attainable=corr_u / ceiling, min_n=CFG["min_cell_n"],
                   n_cells=int(len(cell))),
        importance=top.to_dict("list"), importance_hit_rate=hit,
        prediction_sample=dict(n=int(len(df_mis)),
                               predicted_rate=float(flag_new.mean()),
                               true_rate=float(df_mis["y_true"].mean())),
        experiment_arms=arm_rows, rarity_sweep=sweep,
        runtime_sec=time.time() - t0,
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "imbalanced_prediction_demo.json").write_text(json.dumps(res, indent=1))
    print(f"\nwrote {OUT / 'imbalanced_prediction_demo.json'} ({res['runtime_sec']:.0f}s)")
    return res


if __name__ == "__main__":
    main()
