# =====================================================================
#  mc_size_check.R
#
#  Does the pooled heterogeneity test reject at the right rate?
#
#  A single simulated trial, as in ensemble_hte_demo.R, can show that the
#  procedure recovers a planted effect. It cannot show that the p-values
#  mean what they claim. That requires running the entire procedure on
#  many independent trials in which NO heterogeneity exists, and counting
#  how often it rejects: a test with nominal size 5 percent should reject
#  in at most about 5 percent of those trials. The doubled median p-value
#  is conservative by construction, so the expected finding is a
#  rejection rate below the nominal level, and this script measures it.
#  The same trials with heterogeneity switched on measure power.
#
#  To keep the runtime manageable, the trials here are smaller than the
#  one on the page: n = 1,600 rather than 3,000, and M = 10 repetitions
#  rather than 60. The learners, the tournament, the fold-level
#  regressions and the pooling are identical.
#
#  Run:  Rscript code/mc_size_check.R      (about half an hour on 8 cores)
# =====================================================================

METHODS_LAB_SOURCE_ONLY <- TRUE
this_file <- local({
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[grep("^--file=", a)])
  if (length(f)) normalizePath(f) else file.path(getwd(), "code", "mc_size_check.R")
})
source(file.path(dirname(this_file), "ensemble_hte_demo.R"))

mc <- list(n_null = 150,   # trials without heterogeneity (size)
           n_alt  = 100,   # trials with heterogeneity (power)
           cores  = max(1L, min(8L, detectCores() - 2L)))

cfg_mc <- cfg
cfg_mc$n_clusters <- 400L
cfg_mc$cluster_size <- 4L   # n = 1,600
cfg_mc$M <- 10L
cfg_mc$K <- 2L
cfg_mc$inner_K <- 3L

# One complete run of the procedure on one freshly simulated trial:
# tournament, fold-level BLP and GATES, median pooling. Returns the
# pooled p-values and, for comparison, the p-value a single repetition
# (one K-fold pass) would have reported.
run_once <- function(seed, tau_scale) {
  cfg1 <- cfg_mc
  cfg1$seed <- seed
  cfg1$tau_scale <- tau_scale
  dat <- simulate_trial(cfg1)
  reps <- lapply(seq_len(cfg1$M), function(m) process_repetition(m, dat, cfg1))
  blp_rows <- list(); tb_rows <- list(); r <- 0L
  for (m in seq_along(reps)) {
    rp <- reps[[m]]
    for (k in seq_len(cfg1$K)) {
      idx <- which(rp$folds == k)
      r <- r + 1L
      blp_rows[[r]] <- cbind(rep = m, blp_fold(dat, idx, rp$ite))
      g <- gates_fold(dat, idx, rp$ite, cfg1$n_groups)
      if (!is.null(g)) tb_rows[[length(tb_rows) + 1L]] <- g$top_bottom
    }
  }
  blp <- do.call(rbind, blp_rows)
  b2  <- blp[blp$term == "beta2_het", ]
  tbd <- do.call(rbind, tb_rows)
  one <- b2[b2$rep == 1L, ]
  c(p_beta2    = pool_splits(b2$estimate, b2$se)$p,
    p_gap      = pool_splits(tbd$estimate, tbd$se)$p,
    p_single   = pool_splits(one$estimate, one$se)$p,
    est_beta2  = pool_splits(b2$estimate, b2$se)$est)
}

run_block <- function(n_reps, tau_scale, label, seed0) {
  cat(sprintf("%s: %d trials on %d cores ...\n", label, n_reps, mc$cores))
  t0 <- Sys.time()
  out <- mclapply(seq_len(n_reps), function(i) {
    tryCatch(run_once(seed0 + i, tau_scale), error = function(e) rep(NA_real_, 4))
  }, mc.cores = mc$cores)
  out <- do.call(rbind, out)
  cat(sprintf("  done in %.1f min, %d of %d trials usable\n",
              as.numeric(difftime(Sys.time(), t0, units = "mins")),
              sum(stats::complete.cases(out)), n_reps))
  out[stats::complete.cases(out), , drop = FALSE]
}

rate <- function(p, a) mean(p < a)

null_res <- run_block(mc$n_null, 0, "size under no heterogeneity", 20000L)
alt_res  <- run_block(mc$n_alt, 1, "power under the page's CATE", 40000L)

summ <- function(res) list(
  n = nrow(res),
  beta2_at_05  = rate(res[, "p_beta2"], 0.05),
  beta2_at_10  = rate(res[, "p_beta2"], 0.10),
  gap_at_05    = rate(res[, "p_gap"], 0.05),
  gap_at_10    = rate(res[, "p_gap"], 0.10),
  single_at_05 = rate(res[, "p_single"], 0.05),
  med_est      = median(res[, "est_beta2"])
)
size <- summ(null_res); power <- summ(alt_res)

cat(sprintf("\nSIZE  (nominal 5%%):  beta2 %.1f%%, GATES gap %.1f%%, single repetition %.1f%%\n",
            100 * size$beta2_at_05, 100 * size$gap_at_05, 100 * size$single_at_05))
cat(sprintf("SIZE  (nominal 10%%): beta2 %.1f%%, GATES gap %.1f%%\n",
            100 * size$beta2_at_10, 100 * size$gap_at_10))
cat(sprintf("POWER (nominal 5%%):  beta2 %.1f%%, GATES gap %.1f%%, single repetition %.1f%%\n",
            100 * power$beta2_at_05, 100 * power$gap_at_05, 100 * power$single_at_05))
cat(sprintf("median pooled beta2: %.3f under the null, %.3f under heterogeneity\n",
            size$med_est, power$med_est))

out_dir <- file.path(dirname(dirname(this_file)), "results")
if (!dir.exists(out_dir)) dir.create(out_dir, recursive = TRUE)
write(toJSON(list(config = cfg_mc, n_null = nrow(null_res), n_alt = nrow(alt_res),
                  size = size, power = power),
             auto_unbox = TRUE, digits = 6),
      file.path(out_dir, "hte_size_check.json"))
cat(sprintf("wrote %s\n", file.path(out_dir, "hte_size_check.json")))
