# Methods Lab

Two self-contained, runnable demonstrations of methods I use in applied work.
Both run on **simulated data**, so every number they report can be checked
against the truth that generated it.

**Read them as pages:** <https://www.sgarciatorres.com/methods-lab/>

| | Demo | Language | Runtime |
|---|---|---|---|
| 1 | [Heterogeneous treatment effects from many sample splits](code/ensemble_hte_demo.R) | R | ~10 min |
| 2 | [Predicting a rare outcome with missing survey answers](code/imbalanced_prediction_demo.py) | Python | ~25 min |

## 1. Heterogeneous treatment effects from many sample splits

In an RCT the average effect is the easy part. Learning *for whom* the
treatment works means estimating an effect proxy from the data and then testing
a hypothesis read off that same data. Generic ML (Chernozhukov, Demirer, Duflo
& Fernández-Val) splits the sample — the proxy is learned on one part, the
tests run on the other — and, because a single split is arbitrary, repeats the
split many times and reports medians with doubled p-values, which is valid and
deliberately conservative. Fava (2025, arXiv:2511.04957) proves a central limit
theorem for split-sample averages, an exact and less conservative way to pool;
his package [`ensembleHTE`](https://github.com/bfava/ensembleHTE) implements it
and is the one to use in production work.

This script keeps the conservative median pooling and spells every step out by
hand: a simulated stratified, cluster-randomized trial with known effects; an
R-loss tournament of six learners inside every fold; BLP, GATES and CLAN
estimated fold by fold and pooled, each estimate reported next to the value it
is estimating. A second script, [`mc_size_check.R`](code/mc_size_check.R), runs
the entire procedure on simulated trials with and without heterogeneity and
counts rejections, measuring the size and power of the pooled test.

## 2. Predicting a rare outcome with missing survey answers

A school survey asks a sensitive yes/no question. About a third of students
skip it, and those who skip it are, judging by their other answers, more at
risk. The goal is the share of yes answers in each school × grade × gender
cell, the peer-exposure regressor in a second stage.

Part 1 builds the pipeline on one simulated survey: impute the features
without the outcome, handle the imbalance, cross-fit the model over all
respondents, recalibrate its probabilities, and build the cell shares by
summing the probabilities of the non-respondents. Part 2 repeats the
experiments behind each choice on five simulated surveys. Two results:
oversampling raises recall at a 0.5 cutoff but lowers ranking quality, and
summing recalibrated probabilities gives more accurate cell shares than
counting yes/no labels, with an approximately unbiased second-stage
coefficient. It does not remove all of the non-response bias, and
second-stage standard errors still have to account for the first stage.

Features are named for the role they play (`sig_*` carry signal, `noise_*` are
independent draws), so nothing depends on taking the author's word for which
variables matter.

## Reproduce

```bash
make env     # Python virtual environment + R packages
make all     # run both demos, then rebuild the pages
```

Or step by step:

```bash
Rscript install.R
Rscript code/ensemble_hte_demo.R

python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python code/imbalanced_prediction_demo.py

python3 docs/build.py
```

Each demo writes its numbers to `results/`. The pages in `docs/` are generated
from those files and from the source code itself, so nothing on them is typed
by hand. Seeds are fixed; tested with R 4.5.1 and Python 3.9.6 on macOS. The
HTE demo reproduces exactly. In the rare-outcome demo the oversampling (SMOTE)
experiments can move in the third decimal across versions of scikit-learn and
imbalanced-learn; the conclusions do not. `requirements.txt` pins the versions
the committed results came from.

## Layout

```
code/       the two demos
results/    JSON written by the demos
docs/       generated pages (published with GitHub Pages) and build.py
```

## Author

Sebastian Garcia-Torres, Harvard Center for International Development.
[sgarciatorres.com](https://www.sgarciatorres.com).
