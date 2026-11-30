# =====================================================================
#  ensemble_hte_demo.R
#
#  Heterogeneous treatment effects from many sample splits.
#
#  A small, self-contained, runnable demonstration of generic machine
#  learning inference on heterogeneous treatment effects (Chernozhukov,
#  Demirer, Duflo & Fernandez-Val), with the whole procedure repeated
#  over many sample splits and pooled by median, as those authors
#  recommend.
#
#  The problem.  In an RCT you can always estimate the ATE. If you want to
#  know *for whom* the treatment works, you have to learn a CATE proxy from
#  the data -- and then you are testing a hypothesis you read off the same
#  data. The generic-ML answer is to split: learn the proxy on one part,
#  do inference on the other. A single split is an arbitrary choice, and
#  the answer moves with the seed, so point estimates and p-values are
#  medians over many splits, with the p-values doubled to pay for taking
#  the median -- valid and deliberately conservative. mc_size_check.R
#  measures how conservative. Fava (2025, arXiv:2511.04957) proves a CLT
#  for split-sample AVERAGES, which gives an exact and less conservative
#  pooled estimator; his package `ensembleHTE`
#  (github.com/bfava/ensembleHTE) implements it. This script keeps the
#  median pooling and spells every step out by hand.
#
#  What this script does, end to end:
#    1. simulates a stratified, cluster-randomized trial with a CATE we
#       know (so every number can be checked against truth);
#    2. for each of M repetitions and each of K folds, runs an R-loss
#       TOURNAMENT confined to that fold's training complement -- six
#       candidate learners are fit on part of the complement, scored
#       out-of-sample on the rest, the top k are refit on the whole
#       complement and averaged into the proxy for the held-out fold;
#    3. estimates BLP, GATES and CLAN once per (repetition, fold), on
#       that fold's rows only;
#    4. pools the M*K fold-level estimates by median, with a
#       spread-inflated SE and the doubled median p-value;
#    5. reports the pooled numbers next to the truth and writes
#       ../results/ensemble_hte_demo.json.
#
#  Runtime: ~2-4 minutes on 4 cores at the defaults below.
#
#  Dependencies: ranger, grf, glmnet, xgboost, rpart, sandwich, jsonlite.
#  (`ensembleHTE` itself is not required to run this file: the geometry is
#  spelled out here on purpose, so the mechanics are readable. Use the
#  package for production work.)
# =====================================================================

suppressPackageStartupMessages({
  library(ranger); library(grf); library(glmnet); library(xgboost)
  library(rpart);  library(sandwich); library(jsonlite); library(parallel)
})

cfg <- list(
  n_clusters   = 600,      # households
  cluster_size = 5,        # members per household -> n = 3000
  n_strata     = 8,        # randomization strata
  p_treat      = 0.5,      # nominal assignment probability
  n_x          = 10,       # covariates seen by the learners
  sigma        = 0.7,      # outcome noise
  tau_scale    = 1,        # scales the heterogeneous part of the CATE;
                           # 0 = no heterogeneity (used by mc_size_check.R)
  M            = 60,       # repetitions (production: 200, ~0.1 * n)
  K            = 3,        # outer folds
  n_groups     = 4,        # GATES groups (quartiles)
  inner_K      = 4,        # tournament score share = 1/inner_K of complement
  tournament_k = 3,        # winners kept per tournament
  n_cores      = max(1L, min(4L, detectCores() - 1L)),
  seed         = 12345
)

# ---------------------------------------------------------------------
# 1. Simulated RCT with a known CATE
# ---------------------------------------------------------------------
#  Design features that matter for the estimator and are usually glossed
#  over in toy examples:
#    - randomization is STRATIFIED, so the assignment probability p(s)
#      varies by stratum and is known by design (no propensity model);
#    - assignment is at the CLUSTER level, so inference must cluster and
#      the sample splits must keep clusters intact;
#    - the CATE is driven by three covariates (x1, x2, x4) out of ten and
#      flips sign -- there are losers as well as winners. The ATE is close
#      to zero, so a trial report that stops at the ATE calls this a null
#      result and throws the finding away.

simulate_trial <- function(cfg) {
  set.seed(cfg$seed)
  n_cl <- cfg$n_clusters; cs <- cfg$cluster_size
  cluster_id <- rep(seq_len(n_cl), each = cs)
  n <- n_cl * cs

  stratum_cl <- sample(seq_len(cfg$n_strata), n_cl, replace = TRUE)
  stratum    <- stratum_cl[cluster_id]

  # stratum-specific assignment probability, known by design
  p_stratum <- seq(0.35, 0.65, length.out = cfg$n_strata)

  # assign at cluster level, exactly within stratum (as-randomized counts)
  D_cl <- rep(NA_integer_, n_cl)
  for (s in seq_len(cfg$n_strata)) {
    idx <- which(stratum_cl == s)
    n_t <- round(p_stratum[s] * length(idx))
    D_cl[idx] <- 0L
    D_cl[sample(idx, n_t)] <- 1L
  }
  D <- D_cl[cluster_id]

  # design-based propensity: the realized within-stratum share. This is
  # the exact assignment probability under stratified randomization --
  # not an estimate.
  realized <- tapply(D_cl, stratum_cl, mean)
  prop_score <- as.numeric(realized[as.character(stratum)])

  X <- matrix(rnorm(n * cfg$n_x), n, cfg$n_x,
              dimnames = list(NULL, paste0("x", seq_len(cfg$n_x))))
  # a cluster-level covariate, as in household data
  X[, 3] <- rep(rnorm(n_cl), each = cs)

  # Baseline and true CATE. The CATE mixes a linear term, an interaction
  # between two thresholds, and a third threshold with the opposite sign.
  # No single learner family is right for all three pieces, which is the
  # whole reason to run a tournament instead of picking a favourite.
  mu0  <- 1 + 0.8 * X[, 1] - 0.5 * X[, 2] + 0.4 * X[, 3] * X[, 4] + 0.3 * sin(2 * X[, 5])
  tau  <- cfg$tau_scale * (0.45 * X[, 1] +
    0.90 * (X[, 1] > 0.5) * (X[, 2] > 0) -
    0.55 * (X[, 4] < -0.5)) + 0.02
  eps  <- cfg$sigma * rnorm(n) + rep(0.3 * rnorm(n_cl), each = cs)
  Y    <- mu0 + D * tau + eps

  list(Y = Y, D = D, X = X, tau = tau, prop_score = prop_score,
       stratum = stratum, cluster_id = cluster_id, n = n)
}

# ---------------------------------------------------------------------
# 2. Cluster-respecting fold splits
# ---------------------------------------------------------------------
#  Whole clusters go into the same fold. Otherwise a household's treated
#  member trains the model that predicts its control member, and the
#  held-out fold is not held out at all.

make_cluster_folds <- function(cluster_id, K, seed) {
  set.seed(seed)
  cl <- unique(cluster_id)
  assign_cl <- sample(rep(seq_len(K), length.out = length(cl)))
  names(assign_cl) <- as.character(cl)
  as.integer(assign_cl[as.character(cluster_id)])
}

# ---------------------------------------------------------------------
# 3. Candidate learners for the CATE
# ---------------------------------------------------------------------
#  R-learner construction (Nie & Wager 2021). With m(x) = E[Y|X=x] and the
#  known propensity e(x), write
#       Y - m(x) = (D - e(x)) * tau(x) + error,
#  so tau is the solution of a WEIGHTED least-squares problem with
#       pseudo-outcome  z = (Y - m) / (D - e),
#       weight          w = (D - e)^2.
#  Any regression learner can be dropped into that problem, which is what
#  makes a tournament over learner families possible at all: every
#  candidate is scored on the same loss.
#
#  m(x) is a shared nuisance here (one honest forest per fit-part). The
#  production pipeline refits the baseline per candidate; the simplification
#  is deliberate, and it does not change the geometry being demonstrated.

fit_nuisance <- function(Y, X, idx) {
  rf <- ranger(y = Y[idx], x = X[idx, , drop = FALSE],
               num.trees = 300, min.node.size = 10, num.threads = 1)
  function(Xnew) predict(rf, data = Xnew, num.threads = 1)$predictions
}

CANDIDATES <- c("lm", "glmnet", "grf", "ranger", "xgboost", "rpart")

fit_tau <- function(algo, z, w, X, idx, Xtest) {
  Xf <- X[idx, , drop = FALSE]; zf <- z[idx]; wf <- w[idx]
  # guard: weights can be tiny where D is close to e(x)
  wf <- pmax(wf, 1e-8)
  out <- switch(
    algo,
    lm = {
      d <- data.frame(z = zf, Xf)
      f <- lm(z ~ ., data = d, weights = wf)
      as.numeric(predict(f, newdata = data.frame(Xtest)))
    },
    glmnet = {
      f <- cv.glmnet(Xf, zf, weights = wf, alpha = 0.5, nfolds = 5)
      as.numeric(predict(f, newx = Xtest, s = "lambda.min"))
    },
    grf = {
      f <- regression_forest(Xf, zf, sample.weights = wf,
                             num.trees = 400, num.threads = 1)
      as.numeric(predict(f, Xtest)$predictions)
    },
    ranger = {
      f <- ranger(y = zf, x = Xf, case.weights = wf, num.trees = 400,
                  min.node.size = 15, num.threads = 1)
      as.numeric(predict(f, data = Xtest, num.threads = 1)$predictions)
    },
    xgboost = {
      dtr <- xgb.DMatrix(Xf, label = zf, weight = wf)
      f <- xgb.train(list(objective = "reg:squarederror", max_depth = 3,
                          eta = 0.1, subsample = 0.8, colsample_bytree = 0.8,
                          nthread = 1),
                     dtr, nrounds = 200, verbose = 0)
      as.numeric(predict(f, xgb.DMatrix(Xtest)))
    },
    rpart = {
      d <- data.frame(z = zf, Xf)
      f <- rpart(z ~ ., data = d, weights = wf,
                 control = rpart.control(cp = 0.002, minbucket = 20))
      as.numeric(predict(f, newdata = data.frame(Xtest)))
    },
    stop("unknown learner: ", algo)
  )
  out
}

# R-loss on data the candidate never saw:
#     sum_i w_i [ (Y_i - m(x_i)) - (D_i - e(x_i)) * tau_a(x_i) ]^2
r_loss <- function(Y, m_hat, D, e, tau_hat, w) {
  sum(w * ((Y - m_hat) - (D - e) * tau_hat)^2)
}

# ---------------------------------------------------------------------
# 4. One repetition: confined tournament, then proxy for every fold
# ---------------------------------------------------------------------
#  The confinement is the point. Everything that produces fold k's proxy --
#  candidate fitting, scoring, winner selection, winner refit -- happens
#  strictly inside fold k's training complement. Fold k's rows touch the
#  model only when they are predicted. This is what licenses treating the
#  fold-level regression as an honest out-of-sample test.
#
#      complement (K-1 folds)                    held-out fold k
#      |------- fit part -------|-- score --|    |---- predict ----|
#       fit 6 candidates         rank by          proxy = mean of
#                                R-loss           refit winners
#       winners refit on the WHOLE complement ->

process_repetition <- function(m, dat, cfg) {
  folds <- make_cluster_folds(dat$cluster_id, cfg$K, cfg$seed + 1000L * m)
  n <- dat$n
  ite <- rep(NA_real_, n)
  ite_algo <- matrix(NA_real_, n, length(CANDIDATES),
                     dimnames = list(NULL, CANDIDATES))
  tour <- list(); holdout <- list(); ho <- 0L

  for (k in seq_len(cfg$K)) {
    test_idx <- which(folds == k)
    comp_idx <- which(folds != k)

    # inner cluster-respecting split of the complement: 1/inner_K scores
    inner <- make_cluster_folds(dat$cluster_id[comp_idx], cfg$inner_K,
                                cfg$seed + 7919L * m + k)
    score_idx <- comp_idx[inner == 1L]
    fit_idx   <- setdiff(comp_idx, score_idx)

    # --- (a) nuisance + R-learner pieces on the fit part ---------------
    m_fit  <- fit_nuisance(dat$Y, dat$X, fit_idx)
    m_hat  <- m_fit(dat$X)
    dev    <- dat$D - dat$prop_score
    z      <- (dat$Y - m_hat) / ifelse(abs(dev) < 1e-6, sign(dev) * 1e-6, dev)
    w      <- dev^2

    # --- (b) fit every candidate, score on the held-out score part -----
    sc <- vapply(CANDIDATES, function(a) {
      th <- try(fit_tau(a, z, w, dat$X, fit_idx, dat$X[score_idx, , drop = FALSE]),
                silent = TRUE)
      if (inherits(th, "try-error") || var(th) < .Machine$double.eps) return(NA_real_)
      r_loss(dat$Y[score_idx], m_hat[score_idx], dat$D[score_idx],
             dat$prop_score[score_idx], th, w[score_idx])
    }, numeric(1))

    valid  <- names(sc)[is.finite(sc)]
    winners <- valid[order(sc[valid])][seq_len(min(cfg$tournament_k, length(valid)))]
    tour[[k]] <- data.frame(rep = m, fold = k, algorithm = names(sc),
                            rloss = as.numeric(sc),
                            selected = names(sc) %in% winners)

    # --- (c) refit on the FULL complement, predict fold k --------------
    #  In production only the winners are refitted. Here every candidate
    #  is refitted as well, so that section 3 can show what each learner
    #  would have produced on its own. The proxy is still the equal-weight
    #  average of the winners.
    m_full <- fit_nuisance(dat$Y, dat$X, comp_idx)
    mh     <- m_full(dat$X)
    z2     <- (dat$Y - mh) / ifelse(abs(dev) < 1e-6, sign(dev) * 1e-6, dev)
    for (a in CANDIDATES) {
      th <- try(fit_tau(a, z2, w, dat$X, comp_idx, dat$X[test_idx, , drop = FALSE]),
                silent = TRUE)
      if (inherits(th, "try-error")) next
      ite_algo[test_idx, a] <- th
      ho <- ho + 1L
      holdout[[ho]] <- data.frame(
        rep = m, fold = k, algorithm = a,
        rloss = r_loss(dat$Y[test_idx], mh[test_idx], dat$D[test_idx],
                       dat$prop_score[test_idx], th, w[test_idx]) / length(test_idx))
    }
    ite[test_idx] <- rowMeans(ite_algo[test_idx, winners, drop = FALSE], na.rm = TRUE)
    ho <- ho + 1L
    holdout[[ho]] <- data.frame(
      rep = m, fold = k, algorithm = "ensemble",
      rloss = r_loss(dat$Y[test_idx], mh[test_idx], dat$D[test_idx],
                     dat$prop_score[test_idx], ite[test_idx], w[test_idx]) /
        length(test_idx))
  }
  list(ite = ite, ite_algo = ite_algo, folds = folds,
       tournament = do.call(rbind, tour),
       holdout = do.call(rbind, holdout))
}

# ---------------------------------------------------------------------
# 5. Fold-level inference: BLP, GATES, CLAN
# ---------------------------------------------------------------------
#  One weighted regression per (repetition, fold), on that fold's rows
#  only, with Horvitz-Thompson weights 1/[p(1-p)] and cluster-robust
#  standard errors. The proxy is demeaned and grouped WITHIN the fold --
#  using a full-sample mean or full-sample quantiles would leak the other
#  folds back in.

HT_w <- function(p) 1 / (p * (1 - p))

blp_fold <- function(d, idx, ite) {
  W1 <- d$D[idx] - d$prop_score[idx]
  S  <- ite[idx] - mean(ite[idx])
  W2 <- W1 * S
  f  <- lm(y ~ W1 + W2, data = data.frame(y = d$Y[idx], W1 = W1, W2 = W2),
           weights = HT_w(d$prop_score[idx]))
  V  <- vcovCL(f, cluster = d$cluster_id[idx])
  b  <- coef(f)
  # What each coefficient is estimating in this fold, computed from the
  # true tau the simulation knows: beta1 targets the mean effect, and
  # beta2 targets the slope of the true effect on the demeaned proxy --
  # which exceeds 1 when the proxy is a compressed version of the truth.
  data.frame(term = c("beta1_ate", "beta2_het"),
             estimate = c(b[["W1"]], b[["W2"]]),
             se = c(sqrt(V["W1", "W1"]), sqrt(V["W2", "W2"])),
             target = c(mean(d$tau[idx]), cov(d$tau[idx], S) / var(S)))
}

gates_fold <- function(d, idx, ite, n_groups) {
  q <- quantile(ite[idx], probs = seq(0, 1, length.out = n_groups + 1), type = 7)
  g <- cut(ite[idx], breaks = unique(q), include.lowest = TRUE, labels = FALSE)
  if (length(unique(g)) < n_groups) return(NULL)
  W1 <- d$D[idx] - d$prop_score[idx]
  GW <- model.matrix(~ 0 + factor(g, levels = seq_len(n_groups))) * W1
  colnames(GW) <- paste0("g", seq_len(n_groups))
  f <- lm(y ~ . , data = data.frame(y = d$Y[idx], GW, check.names = FALSE),
          weights = HT_w(d$prop_score[idx]))
  V <- vcovCL(f, cluster = d$cluster_id[idx]); b <- coef(f)
  gn <- paste0("g", seq_len(n_groups))
  est <- b[gn]; se <- sqrt(diag(V)[gn])
  tb_est <- est[[n_groups]] - est[[1]]
  tb_se  <- sqrt(max(V[gn[n_groups], gn[n_groups]] + V[gn[1], gn[1]] -
                       2 * V[gn[n_groups], gn[1]], 0))
  list(groups = data.frame(term = gn, estimate = as.numeric(est),
                           se = as.numeric(se)),
       top_bottom = data.frame(estimate = tb_est, se = tb_se),
       group_id = g)
}

clan_fold <- function(d, idx, g, vars, n_groups) {
  # mean covariate value in the most- vs least-affected group, with a
  # cluster-robust SE for the difference
  do.call(rbind, lapply(vars, function(v) {
    x  <- d$X[idx, v]
    tp <- g == n_groups; bt <- g == 1
    sub <- tp | bt
    f <- lm(x ~ top, data = data.frame(x = x[sub], top = as.integer(tp[sub])))
    V <- vcovCL(f, cluster = d$cluster_id[idx][sub])
    data.frame(variable = v,
               bottom = mean(x[bt]), top = mean(x[tp]),
               estimate = coef(f)[["top"]], se = sqrt(V["top", "top"]))
  }))
}

# ---------------------------------------------------------------------
# 6. Pooling across splits: medians, with the p-value doubled
# ---------------------------------------------------------------------
#  Median aggregation in the spirit of Chernozhukov et al.:
#  Pooled point estimate  = median of the M*K fold-level estimates.
#  Pooled SE              = sqrt( median( se^2 + (est - median)^2 ) ),
#                           the fold-level sampling variance inflated by
#                           the across-split spread, so the reported SE
#                           answers "what would another analyst get with
#                           another seed", not only "what is the noise
#                           within this split".
#  Reported p             = min(1, 2 * min( median_s p+(s), median_s p-(s) ))
#                           with one-sided p+(s) = 1 - Phi(t_s), doubled
#                           as in Chernozhukov et al. to pay for taking
#                           the median over splits. Conservative by
#                           construction; mc_size_check.R measures by how
#                           much. For an exact pooled estimator, average
#                           over splits instead and use the central limit
#                           theorem in Fava (2025), implemented in the
#                           `ensembleHTE` package.

pool_splits <- function(est, se) {
  ok <- is.finite(est) & is.finite(se) & se > 0
  est <- est[ok]; se <- se[ok]
  med <- median(est)
  se_infl <- sqrt(median(se^2 + (est - med)^2))
  t_s <- est / se
  p_med <- min(1, 2 * min(median(1 - pnorm(t_s)), median(pnorm(t_s))))
  data.frame(est = med, se = se_infl, p = p_med,
             p_wald = 2 * pnorm(-abs(med / se_infl)),
             se_naive = mean(se), n_splits = length(est))
}

# ---------------------------------------------------------------------
# 7. Run
# ---------------------------------------------------------------------
#  mc_size_check.R sets METHODS_LAB_SOURCE_ONLY and sources this file for
#  its functions; everything below runs only when the script is run as a
#  script.
if (!exists("METHODS_LAB_SOURCE_ONLY")) {

cat("simulating trial ...\n")
dat <- simulate_trial(cfg)
cat(sprintf("  n = %d in %d clusters, %d strata; p(s) in [%.2f, %.2f]\n",
            dat$n, cfg$n_clusters, cfg$n_strata,
            min(dat$prop_score), max(dat$prop_score)))
cat(sprintf("  true ATE = %.3f;  sd(true CATE) = %.3f;  share with tau<0 = %.1f%%\n",
            mean(dat$tau), sd(dat$tau), 100 * mean(dat$tau < 0)))

cat(sprintf("running %d repetitions x %d folds on %d core(s) ...\n",
            cfg$M, cfg$K, cfg$n_cores))
t0 <- Sys.time()
reps <- mclapply(seq_len(cfg$M), function(m) process_repetition(m, dat, cfg),
                 mc.cores = cfg$n_cores)
cat(sprintf("  done in %.1f s\n", as.numeric(difftime(Sys.time(), t0, units = "secs"))))

clan_vars <- c("x1", "x2", "x4", "x7", "x9")   # x7, x9 play no part in tau
blp_rows <- list(); gat_rows <- list(); tb_rows <- list()
clan_rows <- list(); tour_rows <- list(); ho_rows <- list(); r <- 0L
for (m in seq_along(reps)) {
  rp <- reps[[m]]
  tour_rows[[m]] <- rp$tournament
  ho_rows[[m]]   <- rp$holdout
  for (k in seq_len(cfg$K)) {
    idx <- which(rp$folds == k)
    r <- r + 1L
    blp_rows[[r]] <- cbind(rep = m, blp_fold(dat, idx, rp$ite))
    g <- gates_fold(dat, idx, rp$ite, cfg$n_groups)
    if (is.null(g)) next
    gat_rows[[r]] <- g$groups
    tb_rows[[r]]  <- g$top_bottom
    clan_rows[[r]] <- clan_fold(dat, idx, g$group_id, clan_vars, cfg$n_groups)
  }
}
blp  <- do.call(rbind, blp_rows)
gat  <- do.call(rbind, gat_rows)
tbd  <- do.call(rbind, tb_rows)
clan <- do.call(rbind, clan_rows)
tour <- do.call(rbind, tour_rows)

blp_out <- do.call(rbind, lapply(split(blp, blp$term),
                                 function(d) cbind(term = d$term[1], pool_splits(d$estimate, d$se),
                                                   target = median(d$target))))
gat_out <- do.call(rbind, lapply(split(gat, gat$term),
                                 function(d) cbind(term = d$term[1], pool_splits(d$estimate, d$se))))
tb_out  <- cbind(term = "top_minus_bottom", pool_splits(tbd$estimate, tbd$se))
clan_out <- do.call(rbind, lapply(split(clan, clan$variable), function(d)
  cbind(variable = d$variable[1], pool_splits(d$estimate, d$se),
        bottom = median(d$bottom), top = median(d$top))))

tour_out <- aggregate(cbind(selection_rate = selected) ~ algorithm, tour, mean)
tour_out$median_rloss <- aggregate(rloss ~ algorithm, tour, median)$rloss
tour_out <- tour_out[order(-tour_out$selection_rate), ]

# --- what one run of the procedure would have reported --------------
#  Each repetition is a complete K-fold pass: one seed, one answer. The
#  spread across repetitions is the quantity the many-splits result is
#  there to deal with.
per_rep <- do.call(rbind, lapply(split(blp[blp$term == "beta2_het", ], 
                                       blp$rep[blp$term == "beta2_het"]),
                                 function(d) pool_splits(d$estimate, d$se)))
per_rep_b1 <- do.call(rbind, lapply(split(blp[blp$term == "beta1_ate", ],
                                          blp$rep[blp$term == "beta1_ate"]),
                                    function(d) pool_splits(d$estimate, d$se)))

# --- ensemble against each learner on its own -----------------------
#  Cross-fitted proxies, averaged over repetitions, compared with the
#  truth. Available only because the data was simulated.
proxy_mean <- rowMeans(do.call(cbind, lapply(reps, `[[`, "ite")), na.rm = TRUE)
rank_cor   <- cor(proxy_mean, dat$tau, method = "spearman")

holdout <- do.call(rbind, ho_rows)
solo <- do.call(rbind, lapply(CANDIDATES, function(a) {
  pm <- rowMeans(do.call(cbind, lapply(reps, function(rp) rp$ite_algo[, a])), na.rm = TRUE)
  data.frame(algorithm = a,
             rank_cor = cor(pm, dat$tau, method = "spearman"),
             rmse_cate = sqrt(mean((pm - dat$tau)^2)),
             holdout_rloss = mean(holdout$rloss[holdout$algorithm == a]),
             selection_rate = mean(tour$selected[tour$algorithm == a]))
}))
solo <- rbind(solo, data.frame(
  algorithm = "ensemble",
  rank_cor = rank_cor,
  rmse_cate = sqrt(mean((proxy_mean - dat$tau)^2)),
  holdout_rloss = mean(holdout$rloss[holdout$algorithm == "ensemble"]),
  selection_rate = NA_real_))
solo <- solo[order(solo$holdout_rloss), ]   # the loss the tournament actually minimises

# truth inside each GATES group, for the honest comparison
g_last <- gates_fold(dat, seq_len(dat$n), proxy_mean, cfg$n_groups)
true_by_group <- tapply(dat$tau, g_last$group_id, mean)

cat("\n--- BLP (fold-level, median-pooled) ---\n"); print(blp_out, row.names = FALSE)
cat("\n--- GATES ---\n"); print(rbind(gat_out, tb_out), row.names = FALSE)
cat("\n--- CLAN (most- minus least-affected quartile) ---\n"); print(clan_out, row.names = FALSE)
cat("\n--- Tournament ---\n"); print(tour_out, row.names = FALSE)
cat("\n--- Ensemble vs each learner alone (proxy against the truth) ---\n")
print(solo, row.names = FALSE)
cat(sprintf("\nbeta2 from a single run: median %.2f, range %.2f to %.2f over %d repetitions\n",
            median(per_rep$est), min(per_rep$est), max(per_rep$est), nrow(per_rep)))
cat(sprintf("\nproxy vs true CATE: Spearman rho = %.3f\n", rank_cor))
cat(sprintf("true ATE = %.3f vs BLP beta1 = %.3f\n",
            mean(dat$tau), blp_out$est[blp_out$term == "beta1_ate"]))

# ---------------------------------------------------------------------
# 8. Export
# ---------------------------------------------------------------------
# Resolve ../results relative to THIS file, so the script runs from anywhere.
this_file <- tryCatch({
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[grep("^--file=", a)])
  if (length(f)) normalizePath(f) else NA_character_
}, error = function(e) NA_character_)
out_dir <- if (!is.na(this_file)) file.path(dirname(dirname(this_file)), "results") else "../results"
if (!dir.exists(out_dir)) dir.create(out_dir, recursive = TRUE)

samp <- sample(seq_len(dat$n), min(700, dat$n))
json <- list(
  config = cfg,
  truth = list(ate = mean(dat$tau), sd_cate = sd(dat$tau),
               share_negative = mean(dat$tau < 0),
               by_gates_group = as.numeric(true_by_group)),
  blp = blp_out, gates = gat_out, top_bottom = tb_out,
  clan = clan_out, tournament = tour_out, solo = solo,
  rank_cor = rank_cor,
  fold_level = list(
    beta2 = blp$estimate[blp$term == "beta2_het"],
    beta2_se = blp$se[blp$term == "beta2_het"],
    top_bottom = tbd$estimate
  ),
  per_repetition = list(beta2 = per_rep$est, beta2_se = per_rep$se,
                        beta2_p = per_rep$p,
                        beta1 = per_rep_b1$est, beta1_p = per_rep_b1$p),
  scatter = list(proxy = proxy_mean[samp], truth = dat$tau[samp]),
  runtime_sec = as.numeric(difftime(Sys.time(), t0, units = "secs"))
)
write(toJSON(json, auto_unbox = TRUE, digits = 6, na = "null"),
      file.path(out_dir, "ensemble_hte_demo.json"))
cat(sprintf("\nwrote %s\n", normalizePath(file.path(out_dir, "ensemble_hte_demo.json"))))

}
