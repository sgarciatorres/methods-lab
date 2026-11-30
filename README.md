# Methods Lab

Two self-contained, runnable demonstrations of methods I use in applied work.
Both run on **simulated data**, so every number they report can be checked
against the truth that generated it.

**Read them as pages:** <https://www.sgarciatorres.com/methods-lab/>

| | Demo | Language | Runtime |
|---|---|---|---|
| 1 | [Heterogeneous treatment effects from many sample splits](code/ensemble_hte_demo.R) | R | ~5 min |
| 2 | [Predicting a rare outcome with missing survey answers](code/imbalanced_prediction_demo.py) | Python | ~10 min |

## 1. Heterogeneous treatment effects from many sample splits

In an RCT you can always estimate the average effect. To learn *for whom* the
treatment works you have to learn a CATE proxy from the data, and then you are
testing a hypothesis read off the same data. Generic ML (Chernozhukov, Demirer,
Duflo & Fernández-Val) splits the sample: learn the proxy on one part, do
inference on the other. A single split is arbitrary, though, and the answer
moves with the seed. Fava (2025) gives a central limit theorem for estimators
averaged over many splits, which turns "run it 200 times and pool" into an
inference procedure rather than a robustness check.

The script simulates a stratified, cluster-randomized trial with a known CATE;
within every fold runs an R-loss tournament of six learners and averages the
winners into the proxy; estimates BLP, GATES and CLAN fold by fold; and pools
them, reporting each estimate next to the truth.

> Fava, B. (2025). *Training and Testing with Multiple Splits: A Central Limit
> Theorem for Split-Sample Estimators.* arXiv:2511.04957.
> The mechanics are spelled out by hand here so they are readable; for
> production work use the authors' package,
> [`ensembleHTE`](https://github.com/bfava/ensembleHTE).

## 2. Predicting a rare outcome with missing survey answers

A school survey asks a sensitive yes/no question. About a third of students
skip it, and about 3% of those who answer say yes. The goal is the share of
yes answers in each school × grade × gender cell, the peer-exposure regressor
in a second stage, so the model never needs to be right about any one
student; it needs the cell averages to be right.

Part 1 builds the pipeline end to end: impute, handle the imbalance, choose a
threshold, validate at the cell level. Part 2 runs the experiments that justify
each choice. The headline: **oversampling does not make the model better at
telling who is positive, it makes it less reluctant to say so.** Recall at a
0.5 cutoff rises sharply while ranking quality does not improve. If you need a
rate rather than a watchlist, set the threshold directly.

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
[sgarciatorres.com](https://www.sgarciatorres.com). Code released under the MIT
licence; see [LICENSE](LICENSE).
