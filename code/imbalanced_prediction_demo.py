"""
imbalanced_prediction_demo.py

Predicting a rare outcome, and turning the predictions into shares.

The task. A school survey asks every student whether they carried a weapon
on school property in the past 30 days. About a third of students skip the
question, and those who skip it are, judging by their other answers, more
at risk. The quantity of interest is the share of yes answers in each
school x grade x gender cell, used as a peer-exposure regressor in a second
stage. A share computed from respondents alone is biased, so the missing
answers are predicted from the students' other characteristics.

  PART 1  the pipeline on one simulated survey: impute the features without
          the outcome; choose how to handle the imbalance; cross-fit the
          model over all respondents; recalibrate its probabilities; build
          the cell shares; validate them.
  PART 2  the experiments behind each choice, each repeated on several
          independently simulated surveys (CFG["seeds"]): four treatments
          of the imbalance; how performance changes as the outcome becomes
          rarer; and five ways of building the shares, compared with the
          true shares.

The data are simulated and every feature is named after its role:

    sig_01 .. sig_04        define three regions in which the probability
                            of a yes answer is high (non-linear, jointly)
    sig_05 .. sig_20        moderate linear predictors
    sig_21 .. sig_50        weak linear predictors
    noise_001 .. noise_100  independent draws, unrelated to the outcome

Non-response depends on the observed features (missing at random given
them), not on the answer itself. Filling in the gaps relies on that.

Run:  python code/imbalanced_prediction_demo.py   (about 20 minutes)
Deps: requirements.txt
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
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (average_precision_score, brier_score_loss,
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
    response_on_risk=0.8,     # how much more often students with higher
                              # observed risk skip it (0 = at random)

    # --- the outcome ---------------------------------------------------
    prevalence=0.03,          # share of "yes" among ALL students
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
    seeds=(1, 2, 3, 4, 5),    # independent surveys for the Part 2 experiments
)

CAT_COLS = ["school", "grade"]
CELL = ["school", "grade", "female"]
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

    # Who answered. Students whose OBSERVED characteristics put them at
    # higher risk skip the question more often, so respondents
    # under-represent the yes answers. Given those characteristics,
    # answering does not depend on the answer itself (missing at random),
    # which is the assumption that filling in the gaps relies on.
    obs_risk = np.nan_to_num(df[[f"sig_{i + 1:02d}" for i in range(lo, hi)]].to_numpy()) @ w_mid
    obs_risk = (obs_risk - obs_risk.mean()) / obs_risk.std()
    p_ans = sigmoid(0.6 - cfg["response_on_risk"] * obs_risk - 0.4 * df["female"])
    p_ans = p_ans * (1 - cfg["unanswered_share"]) / p_ans.mean()
    df["answered"] = (rng.random(n) < np.clip(p_ans, 0.02, 0.98)).astype(int)
    df[TARGET] = np.where(df["answered"] == 1, df["y_true"], np.nan)
    df[ID_COL] = np.arange(n)

    sizes = df.groupby("school").size()
    meta = dict(
        n=int(n), n_answered=int(df["answered"].sum()),
        prevalence=float(df.loc[df.answered == 1, TARGET].mean()),
        true_rate_all=float(y_true.mean()),
        true_rate_nonresp=float(df.loc[df.answered == 0, "y_true"].mean()),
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


def make_xgb(n_jobs=1, **kw):
    return xgb.XGBClassifier(random_state=RANDOM_STATE, n_jobs=n_jobs,
                             eval_metric="logloss", enable_categorical=True,
                             tree_method="hist", **kw)


def search(pipe, X, y, cv, n_iter, extra=None):
    s = RandomizedSearchCV(pipe, dict(PARAM_DIST, **(extra or {})), n_iter=n_iter,
                           cv=cv, scoring="average_precision",
                           random_state=RANDOM_STATE, n_jobs=-1, refit=True)
    s.fit(X, y)
    return s


# =====================================================================
#  From predictions to shares
# =====================================================================
#  What the second stage needs is the share of yes answers in each cell.
#  Respondents keep their own answer and each non-respondent contributes
#  a prediction. There are two ways to turn predictions into a share:
#
#    classify and count   label each non-respondent yes or no at a
#                         threshold and count the yes labels. The
#                         threshold reproduces the respondents' share, so
#                         the method carries that share over to groups in
#                         which it is different (Forman, 2008).
#    sum probabilities    add up each non-respondent's probability of a
#                         yes (Bella et al., 2010). This estimates the
#                         expected number of yes answers when the
#                         probabilities are calibrated, which they are not
#                         after class weighting or oversampling; hence the
#                         recalibration below.
#
#  Both use cross-fitted predictions. Each of K models is fitted on K-1
#  folds of the respondents; every respondent is predicted by the one model
#  that did not see it, and every non-respondent by the average of the K
#  models. The threshold and the calibration are therefore estimated from
#  the same models that produce the predictions.

def cross_fit(pipe, X_r, y_r, X_n, k, seed):
    cv = StratifiedKFold(k, shuffle=True, random_state=seed)
    oof = np.zeros(len(y_r))
    fold_id = np.zeros(len(y_r), dtype=int)
    new = np.zeros(len(X_n))
    importance = np.zeros(X_r.shape[1])
    for f, (trn, val) in enumerate(cv.split(X_r, y_r)):
        m = clone(pipe).set_params(xgb__n_jobs=-1).fit(X_r.iloc[trn], y_r.iloc[trn])
        oof[val] = m.predict_proba(X_r.iloc[val])[:, 1]
        fold_id[val] = f
        new += m.predict_proba(X_n)[:, 1] / k
        importance += m.named_steps["xgb"].feature_importances_ / k
    return oof, new, importance, fold_id


def recalibrate(oof, y_r):
    """Isotonic regression of the observed answer on the out-of-fold
    probability. Undoes the inflation from class weighting or oversampling."""
    return IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(oof, y_r)


def recalibrate_oof(oof, y_r, fold_id):
    """Recalibrated probability for each respondent, with the calibration
    estimated on the folds that EXCLUDE them. The check in Part 1 compares
    these to the observed answers, so no student's own answer may enter
    their recalibrated probability."""
    y_r = np.asarray(y_r)
    out = np.zeros_like(oof)
    for f in np.unique(fold_id):
        m = fold_id == f
        out[m] = recalibrate(oof[~m], y_r[~m]).predict(oof[m])
    return out


def cell_shares(df, fill):
    """Share of yes answers per cell over ALL students: respondents keep
    their answer, non-respondents contribute `fill` (in the row order of
    the non-respondents in df)."""
    ans = df["answered"].to_numpy() == 1
    v = df[TARGET].to_numpy(dtype=float).copy()
    v[~ans] = fill
    return df.assign(_v=v).groupby(CELL)["_v"].mean()


def share_metrics(est, true):
    """Agreement of an estimated cell share with the true one. `slope` is
    the coefficient that a second-stage regression on the estimated share
    recovers when the coefficient on the true share is 1."""
    return dict(corr=float(np.corrcoef(true, est)[0, 1]),
                rmse_pp=float(100 * np.sqrt(np.mean((est - true) ** 2))),
                slope=float(np.cov(true, est)[0, 1] / np.var(est, ddof=1)))


def share_table(df, fills, min_n):
    """Compare the respondents-only share and each way of filling in the
    gaps with the true share of all students, in cells of at least min_n."""
    ans = df["answered"].to_numpy() == 1
    g = df.groupby(CELL)
    true, n = g["y_true"].mean(), g.size()
    resp = df[ans].groupby(CELL)[TARGET].mean().reindex(true.index)
    keep = (n >= min_n) & resp.notna()
    observed = df.loc[ans, TARGET].to_numpy(dtype=float)
    est = {"respondents only": resp}
    level = {"respondents only": observed.mean()}
    for k, v in fills.items():
        est[k] = cell_shares(df, v)
        level[k] = np.r_[observed, v].mean()
    overall = df["y_true"].mean()
    rows = [dict(estimator=k, bias_pp=float(100 * (level[k] - overall)),
                 **share_metrics(e[keep].to_numpy(), true[keep].to_numpy()))
            for k, e in est.items()]
    return rows, est, true, n, keep


# =====================================================================
#  Validation that does not need the truth
# =====================================================================
#  With real data, the predictions can only be checked against the
#  respondents. For each cell, the share predicted for its respondents
#  (from the out-of-fold probabilities) is compared with their observed
#  share. If the predictions are right on average at the cell level, a
#  regression of the observed on the predicted share has a slope of one and
#  an intercept of zero. The correlation is reported as well, but there is
#  no simple ceiling for it: the observed shares are noisy, and a model
#  that uses each student's own characteristics can predict part of that
#  noise, so the usual reliability bound does not apply.

def cell_calibration(pred, actual):
    slope = np.cov(pred, actual)[0, 1] / np.var(pred, ddof=1)
    return dict(slope=float(slope), intercept=float(np.mean(actual) - slope * np.mean(pred)),
                corr=float(np.corrcoef(pred, actual)[0, 1]))


# =====================================================================
#  PART 2 experiments, repeated over several simulated surveys
# =====================================================================
#  Each experiment runs on every survey in CFG["seeds"], with fixed
#  hyperparameters, mean imputation and one train/test split per survey,
#  and reports the mean and the range. Part 1 uses one survey and the full
#  procedure.
#
#  The four treatments of the imbalance are scored two ways, because the
#  two scores disagree:
#    PR-AUC      threshold-free: does the model RANK students better?
#    recall@0.5  how many positives clear the default cutoff. It rises
#                whenever predicted probabilities are inflated, whether
#                or not the ranking improved.

def arm_pipelines(y, cat_idx, n_jobs=1):
    spw = float((y == 0).sum() / (y == 1).sum())
    cast = ("cast", FunctionTransformer(cast_cats, validate=False))
    return {
        "nothing": [cast, ("xgb", make_xgb(n_jobs, **FIXED_XGB))],
        "class weighting": [cast, ("xgb", make_xgb(n_jobs, scale_pos_weight=spw, **FIXED_XGB))],
        "SMOTE, ratio 0.3": [
            ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                              sampling_strategy=0.3, random_state=RANDOM_STATE)),
            cast, ("xgb", make_xgb(n_jobs, **FIXED_XGB))],
        "SMOTE, balanced": [
            ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                              sampling_strategy=1.0, random_state=RANDOM_STATE)),
            cast, ("xgb", make_xgb(n_jobs, **FIXED_XGB))],
    }


def _draw(cfg, seed):
    """One simulated survey: the data, the mean-imputed feature matrix of
    all students (imputer fitted on respondents), and who answered."""
    df, _ = simulate(cfg, seed)
    X, _, _, num = build_matrix(df.assign(**{TARGET: df[TARGET].fillna(0)}))
    ans = df["answered"].to_numpy() == 1
    X[num] = SimpleImputer().fit(X.loc[ans, num]).transform(X[num])
    return df, X[FEATURE_COLS], ans


def summarise(rows, key, metrics):
    out = []
    for k in dict.fromkeys(r[key] for r in rows):
        sub = [r for r in rows if r[key] == k]
        d = {key: k, "n_seeds": len(sub)}
        for m in metrics:
            v = np.array([r[m] for r in sub], dtype=float)
            d[m], d[m + "_min"], d[m + "_max"] = float(v.mean()), float(v.min()), float(v.max())
        out.append(d)
    return out


def compare_arms(cfg, seeds):
    cat_idx = [FEATURE_COLS.index(c) for c in CAT_USED]
    rows = []
    for seed in seeds:
        df, X, ans = _draw(cfg, seed)
        Xr, yr = X[ans], df.loc[ans, TARGET].astype(int)
        X_tr, X_te, y_tr, y_te = train_test_split(Xr, yr, test_size=0.25,
                                                  stratify=yr, random_state=seed)
        for name, steps in arm_pipelines(y_tr, cat_idx, n_jobs=-1).items():
            p = ImbPipeline(steps).fit(X_tr, y_tr).predict_proba(X_te)[:, 1]
            yh = (p >= 0.5).astype(int)
            rows.append(dict(arm=name, seed=seed,
                             pr_auc=float(average_precision_score(y_te, p)),
                             roc_auc=float(roc_auc_score(y_te, p)),
                             recall_half=float(recall_score(y_te, yh)),
                             precision_half=float(precision_score(y_te, yh, zero_division=0)),
                             flagged=float(yh.mean()),
                             mean_prob=float(p.mean()), observed=float(y_te.mean())))
        print(f"  survey {seed}: " + " | ".join(
            f"{r['arm']} {r['pr_auc']:.3f} / {r['recall_half']:.3f}" for r in rows[-4:]))
    return summarise(rows, "arm", ["pr_auc", "roc_auc", "recall_half",
                                   "precision_half", "flagged", "mean_prob", "observed"]), rows


def rarity_sweep(cfg, seeds, levels=(0.030, 0.020, 0.010)):
    """Lower the share of positive cases at a fixed sample size. PR-AUC
    falls with it, because the PR-AUC of random ranking equals that share;
    ROC-AUC does not; lift rises. The SMOTE comparison is repeated at each
    level, because rarer outcomes are where oversampling is usually tried."""
    rows = []
    for prev in levels:
        c = dict(cfg)
        c.update(prevalence=prev, missing_rate=0.0)
        for seed in seeds:
            df, X, ans = _draw(c, seed)
            Xr, yr = X[ans].drop(columns=CAT_USED), df.loc[ans, TARGET].astype(int)
            X_tr, X_te, y_tr, y_te = train_test_split(Xr, yr, test_size=0.25,
                                                      stratify=yr, random_state=seed)
            spw = float((y_tr == 0).sum() / (y_tr == 1).sum())
            pw = make_xgb(-1, scale_pos_weight=spw, **FIXED_XGB).fit(
                X_tr, y_tr).predict_proba(X_te)[:, 1]
            ps = ImbPipeline([("s", SMOTE(sampling_strategy=0.3, k_neighbors=5,
                                          random_state=RANDOM_STATE)),
                              ("m", make_xgb(-1, **FIXED_XGB))]).fit(
                X_tr, y_tr).predict_proba(X_te)[:, 1]
            base = float(y_te.mean())
            top = np.argsort(-pw)[:int(round(base * len(y_te)))]
            ap_w, ap_s = average_precision_score(y_te, pw), average_precision_score(y_te, ps)
            rows.append(dict(level=prev, seed=seed, prevalence=float(yr.mean()),
                             n=int(len(yr)), n_positive=int(yr.sum()),
                             weighted=float(ap_w), roc_auc=float(roc_auc_score(y_te, pw)),
                             lift=float(y_te.to_numpy()[top].mean() / base),
                             smote=float(ap_s), ratio=float(ap_s / ap_w)))
        r = summarise([x for x in rows if x["level"] == prev], "level",
                      ["prevalence", "weighted", "roc_auc", "lift", "ratio"])[0]
        print(f"  prevalence {r['prevalence']:.4f}  PR-AUC {r['weighted']:.3f}  "
              f"ROC {r['roc_auc']:.3f}  lift {r['lift']:.1f}x  SMOTE/weighting {r['ratio']:.2f}")
    return summarise(rows, "level", ["prevalence", "n", "n_positive", "weighted",
                                     "roc_auc", "lift", "smote", "ratio"]), rows


SHARE_ORDER = ["respondents only", "classify and count, refitted model",
               "classify and count, cross-fitted", "sum of probabilities, uncorrected",
               "sum of probabilities, recalibrated", "sum of true probabilities (benchmark)"]


def share_experiment(cfg, seeds):
    """Five ways of filling in the gaps, against the true cell shares."""
    rows = []
    for seed in seeds:
        df, X, ans = _draw(cfg, seed)
        Xr, yr, Xn = X[ans], df.loc[ans, TARGET].astype(int), X[~ans]
        spw = float((yr == 0).sum() / (yr == 1).sum())
        pipe = ImbPipeline([("cast", FunctionTransformer(cast_cats, validate=False)),
                            ("xgb", make_xgb(scale_pos_weight=spw, **FIXED_XGB))])
        oof, new, _, _ = cross_fit(pipe, Xr, yr, Xn, cfg["cv_folds"], seed)
        refit = clone(pipe).set_params(xgb__n_jobs=-1).fit(Xr, yr).predict_proba(Xn)[:, 1]
        thr = np.quantile(oof, 1 - yr.mean())
        fills = {
            "classify and count, refitted model": (refit >= thr).astype(float),
            "classify and count, cross-fitted": (new >= thr).astype(float),
            "sum of probabilities, uncorrected": new,
            "sum of probabilities, recalibrated": recalibrate(oof, yr).predict(new),
            "sum of true probabilities (benchmark)": df.loc[~ans, "p_true"].to_numpy(),
        }
        r, *_ = share_table(df, fills, cfg["min_cell_n"])
        for x in r:
            x["seed"] = seed
        rows += r
        print(f"  survey {seed}: " + " | ".join(
            f"{x['estimator'].split(',')[0][:12]} {x['bias_pp']:+.2f}pp/{x['slope']:.2f}" for x in r))
    return summarise(rows, "estimator", ["bias_pp", "corr", "rmse_pp", "slope"]), rows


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
          f"{meta['n_positives_answered']} said yes ({meta['prevalence']:.4f}); "
          f"true rate {meta['true_rate_all']:.4f} overall, "
          f"{meta['true_rate_nonresp']:.4f} among those who skipped it")
    print(f"  features: {meta['n_signal']} with signal "
          f"({meta['n_region_features']} defining the regions, {meta['n_mid']} moderate, "
          f"{meta['n_weak']} weak), {meta['n_noise']} pure noise, "
          f"plus school, grade and gender = {meta['n_features']} in all")

    df_obs = df[df[TARGET].notna()].copy()
    df_mis = df[df[TARGET].isna()].copy()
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

    # the non-respondents go through the same imputer, without refitting
    X_new, _, _, _ = build_matrix(df_mis.assign(**{TARGET: 0}))
    X_new = pd.DataFrame(imputer.transform(X_new[num_cols]), columns=num_cols,
                         index=X_new.index).join(X_new[CAT_USED].astype("int64"))[FEATURE_COLS]

    X_tr, X_te, y_tr, y_te = train_test_split(
        X_imp, y, test_size=0.25, stratify=y, random_state=RANDOM_STATE)
    print(f"train {len(X_tr):,} ({int(y_tr.sum())} positive) | "
          f"test {len(X_te):,} ({int(y_te.sum())} positive)")
    cv = StratifiedKFold(n_splits=CFG["cv_folds"], shuffle=True,
                         random_state=RANDOM_STATE)

    # ---------------- PART 1: the pipeline -----------------------------
    print("\nPART 1 -- the pipeline")
    print("treatment A: SMOTENC inside the folds, then XGBoost ...")
    s_a = search(ImbPipeline([
        ("smote", SMOTENC(categorical_features=cat_idx, k_neighbors=5,
                          random_state=RANDOM_STATE)),
        ("cast", FunctionTransformer(cast_cats, validate=False)),
        ("xgb", make_xgb()),
    ]), X_tr, y_tr, cv, CFG["n_iter"], extra=SMOTE_GRID)
    print(f"  chosen oversampling ratio: {s_a.best_params_['smote__sampling_strategy']}")

    print("treatment B: class weighting, no resampling ...")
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
                            test_roc_auc=0.5, brier=float(y_te.mean() * (1 - y_te.mean())),
                            mean_prob=float(y_te.mean()), best_params={})
    best_name = max(("smotenc", "weighted"), key=lambda k: arms[k]["cv_pr_auc"])
    best = {"smotenc": s_a, "weighted": s_b}[best_name].best_estimator_
    lift = arms[best_name]["test_pr_auc"] / arms["baseline"]["test_pr_auc"]
    print(f"  selected on CV: {best_name} ({lift:.0f}x the PR-AUC of random ranking)")

    # --- cross-fit the selected pipeline, recalibrate ------------------
    print("cross-fitting the selected pipeline on all respondents ...")
    oof, new, importance, fold_id = cross_fit(best, X_imp, y, X_new, CFG["cv_folds"], RANDOM_STATE)
    cal_new = recalibrate(oof, y).predict(new)
    cal_oof = recalibrate_oof(oof, y, fold_id)
    thr = float(np.quantile(oof, 1 - prevalence))
    print(f"  mean probability among respondents: {oof.mean():.4f} as predicted, "
          f"{cal_oof.mean():.4f} recalibrated, {prevalence:.4f} observed")

    # --- the share in each cell ----------------------------------------
    fills = {
        "classify and count": (new >= thr).astype(float),
        "sum of probabilities, uncorrected": new,
        "sum of probabilities, recalibrated": cal_new,
        "sum of true probabilities (benchmark)": df_mis["p_true"].to_numpy(),
    }
    share_rows, est, true, n_all, keep = share_table(df, fills, CFG["min_cell_n"])
    print(f"  cell shares against the truth ({int(keep.sum())} cells of at least "
          f"{CFG['min_cell_n']} students):")
    for r in share_rows:
        print(f"    {r['estimator']:<38} level {r['bias_pp']:+.2f} pp | corr {r['corr']:.3f} | "
              f"RMSE {r['rmse_pp']:.2f} pp | second-stage slope {r['slope']:.2f}")
    nonresp = dict(n=int(len(df_mis)), true=float(df_mis["y_true"].mean()),
                   classify_count=float(fills["classify and count"].mean()),
                   sum_probs=float(cal_new.mean()))
    print(f"  non-respondents: true share {nonresp['true']:.4f}; classify and count "
          f"{nonresp['classify_count']:.4f}; recalibrated probabilities {nonresp['sum_probs']:.4f}")
    pick = "sum of probabilities, recalibrated"
    cells = dict(n=n_all[keep].astype(int).tolist(), true=true[keep].round(5).tolist(),
                 est=est[pick][keep].round(5).tolist(),
                 **{k: v for k, v in next(r for r in share_rows if r["estimator"] == pick).items()
                    if k in ("corr", "slope", "rmse_pp", "bias_pp")})

    # --- the check that is possible without the truth ------------------
    rc = (df_obs[CELL].assign(actual=y.to_numpy(), pred=cal_oof)
          .groupby(CELL).agg(n=("actual", "size"), actual=("actual", "mean"),
                             pred=("pred", "mean")))
    rc = rc[rc["n"] >= CFG["min_cell_n"]]
    validation = dict(**cell_calibration(rc["pred"].to_numpy(), rc["actual"].to_numpy()),
                      n_cells=int(len(rc)), min_n=CFG["min_cell_n"])
    print(f"  check on respondents, {len(rc)} cells: observed on predicted share, slope "
          f"{validation['slope']:.2f}, intercept {validation['intercept']:+.4f}, "
          f"correlation {validation['corr']:.3f}")

    top = (pd.DataFrame({"feature": FEATURE_COLS, "importance": importance})
           .sort_values("importance", ascending=False).head(15))
    top["role"] = np.where(
        top["feature"].str.startswith("sig_"), "signal",
        np.where(top["feature"].str.startswith("noise_"), "noise", "cell identifier"))
    hit = float((top["role"] != "noise").mean())
    print(f"  top-15 features: {hit:.0%} signal or cell identifiers, in a feature "
          f"space that is {meta['noise_share']:.0%} noise")

    # ---------------- PART 2: the experiments --------------------------
    seeds = list(CFG["seeds"])
    print(f"\nPART 2 -- the experiments, each on {len(seeds)} simulated surveys")
    print("four treatments of the imbalance (PR-AUC / recall at 0.5):")
    arm_summary, arm_rows = compare_arms(CFG, seeds)
    print("how rare is too rare?")
    sweep_summary, sweep_rows = rarity_sweep(CFG, seeds)
    print("five ways of building the cell shares (level bias / second-stage slope):")
    share_summary, share_seed_rows = share_experiment(CFG, seeds)

    res = dict(
        config=CFG, meta=meta, prevalence=prevalence,
        n_train=int(len(X_tr)), n_test=int(len(X_te)),
        n_pos_train=int(y_tr.sum()), n_pos_test=int(y_te.sum()),
        arms=arms, selected=best_name, lift_over_baseline=lift,
        smote_ratio=s_a.best_params_["smote__sampling_strategy"],
        calibration=dict(raw=float(oof.mean()), recalibrated=float(cal_oof.mean()),
                         observed=prevalence),
        threshold=thr, nonresp=nonresp,
        shares=dict(rows=share_rows, n_cells=int(keep.sum()), min_n=CFG["min_cell_n"]),
        cells=cells, validation=validation,
        importance=top.to_dict("list"), importance_hit_rate=hit,
        seeds=seeds,
        experiment_arms=arm_summary, experiment_arms_by_seed=arm_rows,
        rarity_sweep=sweep_summary, rarity_sweep_by_seed=sweep_rows,
        share_seeds=share_summary, share_seeds_by_seed=share_seed_rows,
        runtime_sec=time.time() - t0,
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "imbalanced_prediction_demo.json").write_text(json.dumps(res, indent=1))
    print(f"\nwrote {OUT / 'imbalanced_prediction_demo.json'} ({res['runtime_sec']:.0f}s)")
    return res


if __name__ == "__main__":
    main()
