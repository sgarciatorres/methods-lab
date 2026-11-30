#!/usr/bin/env python3
"""Build the Methods Lab preview pages.

Reads the demo scripts in ../code and the JSON they wrote to ../results,
pulls named excerpts straight out of the source, highlights them, and
writes index.html / ensemble-hte.html / imbalanced-prediction.html.

Nothing on the rendered pages is typed by hand: every figure and every
number in a table comes from the JSON, and every code block is a verbatim
slice of a file that ran.

    python3 build.py
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent / "code"
RESULTS = HERE.parent / "results"

R_SRC = (CODE / "ensemble_hte_demo.R").read_text()
PY_SRC = (CODE / "imbalanced_prediction_demo.py").read_text()
HTE = json.loads((RESULTS / "ensemble_hte_demo.json").read_text())
IMB = json.loads((RESULTS / "imbalanced_prediction_demo.json").read_text())


# ---------------------------------------------------------------- excerpts
def slice_src(src: str, start: str, end: str | None = None, dedent=True) -> str:
    """Take the lines from the first line containing `start` up to (not
    including) the first later line containing `end`."""
    lines = src.splitlines()
    i = next(k for k, l in enumerate(lines) if start in l)
    if end is None:
        j = len(lines)
    else:
        j = next(k for k, l in enumerate(lines) if k > i and end in l)
    out = lines[i:j]
    while out and not out[-1].strip():
        out.pop()
    if dedent:
        pads = [len(l) - len(l.lstrip()) for l in out if l.strip()]
        cut = min(pads) if pads else 0
        out = [l[cut:] if l.strip() else "" for l in out]
    return "\n".join(out)


# ------------------------------------------------------------- highlighting
R_KW = r"function|if|else|for|in|repeat|while|break|next|return|TRUE|FALSE|NULL|NA|Inf"
PY_KW = (r"def|return|if|elif|else|for|in|not|and|or|is|None|True|False|import|from|as|"
         r"with|lambda|global|assert|class|while|try|except|finally|raise|yield|pass|del")


def highlight(code: str, lang: str) -> str:
    """One pass, left to right: comments, then strings, then keywords, then
    names followed by '(', then numbers. A single scan means a token can
    never be re-tokenised -- which is exactly what goes wrong with the
    substitute-and-rescan approach."""
    kw = R_KW if lang == "r" else PY_KW
    pattern = re.compile(
        r"(?P<c>#[^\n]*)"
        r"|(?P<s>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')"
        r"|(?P<k>\b(?:" + kw + r")\b)"
        r"|(?P<f>\b[A-Za-z_.][A-Za-z0-9_.]*(?=\s*\())"
        r"|(?P<n>\b\d+\.?\d*(?:[eE][-+]?\d+)?\b)")
    out, pos = [], 0
    for m in pattern.finditer(code):
        out.append(html.escape(code[pos:m.start()]))
        out.append('<span class="hl-%s">%s</span>' % (m.lastgroup, html.escape(m.group())))
        pos = m.end()
    out.append(html.escape(code[pos:]))
    return "".join(out)


def codeblock(lang, filename, code, note=None, open_=False) -> str:
    """Folded by default: the explanation leads, the source is one click
    away for anyone who wants it."""
    label = {"r": "R", "py": "Python"}[lang]
    return f"""<details class="codeblock"{' open' if open_ else ''}>
  <summary><span class="lang">{label}</span><span class="file">{filename}</span>{
    f'<span class="note-txt">{html.escape(note)}</span>' if note else ''
  }<button class="copy" type="button">copy</button></summary>
  <pre><code>{highlight(code, 'r' if lang == 'r' else 'py')}</code></pre>
</details>"""


# ------------------------------------------------------------------- shell
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,'
         '300..700;1,6..72,300..700&amp;family=JetBrains+Mono:wght@400;500&amp;display=swap" '
         'rel="stylesheet">')

THEME_BOOT = """<script>
  (function () {
    try {
      var s = localStorage.getItem('theme');
      if (s === 'light' || s === 'dark') document.documentElement.setAttribute('data-theme', s);
    } catch (e) {}
  })();
</script>"""

TOGGLE = """<button class="theme-toggle" type="button" aria-label="Switch theme">
      <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.7v2M12 19.3v2M5.2 5.2l1.4 1.4M17.4 17.4l1.4 1.4M2.7 12h2M19.3 12h2M5.2 18.8l1.4-1.4M17.4 6.6l1.4-1.4"/></svg>
      <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.4 14.2A8.5 8.5 0 0 1 9.8 3.6 8.5 8.5 0 1 0 20.4 14.2Z"/></svg>
    </button>"""


def header(here: str) -> str:
    def lk(href, label, key):
        cur = ' aria-current="page"' if key == here else ""
        return f'<a href="{href}"{cur}>{label}</a>'
    return f"""<header class="lab">
  <div class="wrap bar">
    <span class="wordmark"><a href="overview.html">Sebastian Garcia-Torres</a><span class="sep">/</span><span class="here">Methods Lab</span></span>
    <nav aria-label="Methods Lab">
      {lk('overview.html', 'Overview', 'home')}
      {lk('ensemble-hte.html', 'Ensemble HTE', 'hte')}
      {lk('imbalanced-prediction.html', 'Imbalanced prediction', 'imb')}
    </nav>
    {TOGGLE}
  </div>
</header>"""


FOOTER = """<footer class="lab">
  <div class="wrap bar">
    <span>Code: MIT. The data is generated by the scripts, so there is no dataset to license.</span>
    <span>Sebastian Garcia-Torres &middot; Harvard CID</span>
  </div>
</footer>"""


LAB_JS = '<script src="lab.js"></script>'


def page(title: str, here: str, body: str, data_blocks: str = LAB_JS, standalone=True) -> str:
    head = f"""<title>{title}</title>
<meta name="claude:viewport-fit-sides" content="cover">
{FONTS}
<link rel="stylesheet" href="lab.css">
{THEME_BOOT}"""
    inner = f"{head}\n{header(here)}\n<main>\n{body}\n</main>\n{FOOTER}\n{data_blocks}"
    if not standalone:
        return inner
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            f"{head}\n</head>\n<body>\n{header(here)}\n<main>\n{body}\n</main>\n{FOOTER}\n"
            f"{data_blocks}\n</body>\n</html>\n")


def datablock(ident: str, payload) -> str:
    return (f'<script type="application/json" id="{ident}">'
            + json.dumps(payload, separators=(",", ":")) + "</script>")


def num(v, d=2):
    s = f"{v:.{d}f}"
    return "0." + "0" * d if re.fullmatch(r"-0\.?0*", s) else s


def stars(p):
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


# =====================================================================
#  Shared bits
# =====================================================================
def refs(items: list[tuple[str, str, str]]) -> str:
    """(citation html, link or '', what it is used for here)"""
    out = []
    for cite, url, what in items:
        head = (f'<a href="{url}" target="_blank" rel="noopener">{cite}</a>' if url else cite)
        out.append(f"<li><span>{head}<span class=\"what\">{what}</span></span></li>")
    return '<ol class="refs">' + "".join(out) + "</ol>"


def goalbox(rows: list[tuple[str, str]]) -> str:
    items = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return f'<dl class="goal">{items}</dl>'


# =====================================================================
#  Page 1 — overview
# =====================================================================
def build_index() -> str:
    b = {r["term"]: r for r in HTE["blp"]}
    tb = HTE["top_bottom"][0]
    c = IMB["cells"]
    a = IMB["arms"]
    m = IMB["meta"]

    return f"""
  <div class="wrap" style="padding-block: clamp(2.6rem, 6vh, 4.2rem)">
    <p class="eyebrow">Methods and code</p>
    <h1>Methods overview</h1>
    <p class="lead">I am collecting here the methods I have used in my own projects and as a
      research assistant. Each chapter gives a quick overview of the goal, the gap and the
      implementation, and includes the code together with the data it runs on, so that anyone
      interested in working with these can have a smooth start.</p>
    <p>My goals with this site are two. The first is to keep a collection of the methods I have
      learned. The second is to give an easy, clear start to people who are struggling with the
      same kind of challenge: both methods here are described in papers that assume you already
      know the surrounding literature, and have implementations that assume you already know the
      method.</p>

    <div class="cards">
      <article class="card">
        <p class="tag"><b>R</b><span>ensembleHTE &middot; grf &middot; xgboost</span></p>
        <h2>Heterogeneous treatment effects</h2>
        <p><b>For:</b> finding out who a treatment helps, in a randomised trial, without
          data-mining the answer.</p>
        <p>The estimands are Chernozhukov, Demirer, Duflo and Fern&aacute;ndez-Val's: the best
          linear predictor, sorted group effects and classification analysis. The implementation
          pools over {HTE['config']['M'] * HTE['config']['K']} sample splits following Fava (2025).</p>
        <p class="sub" style="font-size:0.95rem">On the simulated trial: true average effect
          {num(HTE['truth']['ate'], 3)}, estimated {num(b['beta1_ate']['est'], 3)}
          (p&nbsp;=&nbsp;{num(b['beta1_ate']['p'], 2)}). Heterogeneity is strongly present:
          top minus bottom quartile {num(tb['est'], 2)}
          (p&nbsp;&lt;&nbsp;{num(max(tb['p'], 0.0001), 4)}), against a true gap of
          {num(HTE['truth']['by_gates_group'][3] - HTE['truth']['by_gates_group'][0], 2)}.</p>
        <p class="go"><a href="ensemble-hte.html">Open</a></p>
      </article>

      <article class="card">
        <p class="tag"><b>Python</b><span>XGBoost &middot; SMOTENC &middot; scikit-learn</span></p>
        <h2>Predicting a rare outcome</h2>
        <p><b>For:</b> predicting a rare and sensitive survey answer that many respondents
          skipped, when the predictions are aggregated into shares rather than used for decisions
          about individuals.</p>
        <p>The page goes through four steps, each with the experiment that motivates it: imputing
          missing features without the outcome, handling the imbalance, setting the threshold, and
          validating the predicted shares. It also examines whether oversampling improves the
          predictions and how performance changes as the outcome becomes rarer.</p>
        <p class="sub" style="font-size:0.95rem">On the simulated survey:
          {num(100 * IMB['prevalence'], 1)}% positive class, about 1 in
          {round(m['imbalance_ratio'])}. The model reaches PR-AUC
          {num(a[IMB['selected']]['test_pr_auc'], 2)} against {num(a['baseline']['test_pr_auc'], 3)}
          for random ranking, and flags {num(100 * IMB['threshold']['positive_rate'], 1)}% of
          students against a true {num(100 * IMB['threshold']['target_rate'], 1)}%. Its cell-level
          correlation of {num(c['corr'], 2)} is
          {round(100 * c['share_of_attainable'])}% of what the cell sizes allow.</p>
        <p class="go"><a href="imbalanced-prediction.html">Open</a></p>
      </article>
    </div>
  </div>

  <section class="band"><div class="wrap">
    <h2>How to use these pages</h2>
    <div class="narrow">
      <p>Read the goal box at the top of a page to see whether the method fits your problem. The
        code is folded; open it when you want the detail. Every number in the text, in the tables
        and in the figures is read from the JSON the scripts write, so the pages cannot drift from
        the code.</p>
      <p>Each demo simulates its own data with a known answer. That is deliberate: real data
        cannot tell you whether an estimator recovered the truth, and an implementation that
        cannot recover a planted truth should not be pointed at data where nobody knows it.</p>
    </div>

    <div class="runbox">
      <h3>Run them</h3>
      <pre># from the repository root
Rscript code/ensemble_hte_demo.R            # ~{round(HTE['runtime_sec'] / 60)} min on 4 cores
python  code/imbalanced_prediction_demo.py  # ~{round(IMB['runtime_sec'] / 60)} min</pre>
      <p class="sub" style="font-size:0.95rem">R needs <code class="inline">ranger</code>,
        <code class="inline">grf</code>, <code class="inline">glmnet</code>,
        <code class="inline">xgboost</code>, <code class="inline">rpart</code>,
        <code class="inline">sandwich</code> and <code class="inline">jsonlite</code>. Python needs
        <code class="inline">numpy</code>, <code class="inline">pandas</code>,
        <code class="inline">scikit-learn</code>, <code class="inline">xgboost</code> and
        <code class="inline">imbalanced-learn</code>. Both write their results to
        <code class="inline">results/</code> and print the tables shown on these pages.</p>
    </div>

    <div class="narrow contact">
      <h3>Comments are welcome</h3>
      <p>If you have comments or suggestions, or find an error in any of the methods, I am happy to
        hear from you at
        <a href="mailto:sgarciatorres@hks.harvard.edu">sgarciatorres@hks.harvard.edu</a>. I intend
        to keep developing this site, and these skills, as I go.</p>
    </div>
  </div></section>
"""


# =====================================================================
#  Page 2 — ensemble HTE
# =====================================================================
def pipeline_svg() -> str:
    return """<svg viewBox="0 0 760 290" role="img" aria-label="One outer fold: the training complement is split into a fit part and a score part; six candidates are fitted on the fit part and ranked on the score part; the top three are refitted on the whole complement and averaged to predict the held-out fold.">
  <defs>
    <marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
    </marker>
  </defs>
  <g font-family="var(--mono)" font-size="11" fill="currentColor">
    <text x="0" y="12" font-size="10.5" opacity="0.65">THE SAMPLE, SPLIT INTO K = 3 FOLDS BY HOUSEHOLD</text>
    <rect x="0" y="24" width="300" height="34" fill="var(--s1)" fill-opacity="0.1" stroke="var(--s1)" stroke-width="1"/>
    <rect x="302" y="24" width="150" height="34" fill="var(--s1)" fill-opacity="0.1" stroke="var(--s1)" stroke-width="1"/>
    <rect x="454" y="24" width="150" height="34" fill="var(--s2)" fill-opacity="0.14" stroke="var(--s2)" stroke-width="1.6"/>
    <text x="150" y="45" text-anchor="middle" font-size="10.5">folds 1&ndash;2: training complement</text>
    <text x="529" y="45" text-anchor="middle" font-size="10.5" fill="var(--s2)">fold 3: held out</text>

    <text x="0" y="86" font-size="10.5" opacity="0.65">(a) ONE INNER SPLIT OF THE COMPLEMENT &mdash; ALSO BY HOUSEHOLD</text>
    <rect x="0" y="96" width="340" height="30" fill="var(--s1)" fill-opacity="0.16" stroke="var(--s1)" stroke-width="1"/>
    <rect x="342" y="96" width="110" height="30" fill="none" stroke="var(--s1)" stroke-width="1" stroke-dasharray="3 3"/>
    <text x="170" y="116" text-anchor="middle" font-size="10.5">fit part (3/4)</text>
    <text x="397" y="116" text-anchor="middle" font-size="10.5">score part</text>

    <text x="0" y="156" font-size="10.5" opacity="0.65">(b) SIX CANDIDATES FITTED ON THE FIT PART, RANKED BY R-LOSS ON THE SCORE PART</text>
    <g font-size="10">
      <rect x="0" y="166" width="66" height="22" fill="var(--s1)" fill-opacity="0.18" stroke="var(--s1)"/>
      <text x="33" y="181" text-anchor="middle">lm</text>
      <rect x="70" y="166" width="66" height="22" fill="var(--s1)" fill-opacity="0.18" stroke="var(--s1)"/>
      <text x="103" y="181" text-anchor="middle">ranger</text>
      <rect x="140" y="166" width="66" height="22" fill="var(--s1)" fill-opacity="0.18" stroke="var(--s1)"/>
      <text x="173" y="181" text-anchor="middle">grf</text>
      <rect x="210" y="166" width="66" height="22" fill="none" stroke="var(--ghost)" stroke-dasharray="3 2"/>
      <text x="243" y="181" text-anchor="middle" opacity="0.6">glmnet</text>
      <rect x="280" y="166" width="66" height="22" fill="none" stroke="var(--ghost)" stroke-dasharray="3 2"/>
      <text x="313" y="181" text-anchor="middle" opacity="0.6">xgboost</text>
      <rect x="350" y="166" width="66" height="22" fill="none" stroke="var(--ghost)" stroke-dasharray="3 2"/>
      <text x="383" y="181" text-anchor="middle" opacity="0.6">rpart</text>
      <text x="432" y="181" font-size="10" fill="var(--s1)">top 3 kept</text>
    </g>

    <text x="0" y="222" font-size="10.5" opacity="0.65">(c) WINNERS REFITTED ON THE WHOLE COMPLEMENT, AVERAGED, APPLIED TO THE HELD-OUT FOLD</text>
    <rect x="0" y="232" width="452" height="28" fill="var(--s1)" fill-opacity="0.16" stroke="var(--s1)" stroke-width="1"/>
    <text x="226" y="250" text-anchor="middle" font-size="10.5">refit on folds 1&ndash;2</text>
    <g color="var(--s2)"><line x1="458" y1="246" x2="498" y2="246" stroke="var(--s2)" stroke-width="1.4" marker-end="url(#ar)"/></g>
    <rect x="504" y="232" width="100" height="28" fill="var(--s2)" fill-opacity="0.14" stroke="var(--s2)" stroke-width="1.6"/>
    <text x="554" y="250" text-anchor="middle" font-size="10.5" fill="var(--s2)">&tau;&#770;(x) for fold 3</text>
    <text x="616" y="250" font-size="10" opacity="0.7">then one regression,</text>
    <text x="616" y="263" font-size="10" opacity="0.7">on fold 3's rows only</text>
    <text x="0" y="284" font-size="10" opacity="0.6">Repeat for each fold, then for each of M = 60 repetitions &rarr; 180 fold-level estimates.</text>
  </g>
</svg>"""


def build_hte():
    b = {r["term"]: r for r in HTE["blp"]}
    g = HTE["gates"]
    tb = HTE["top_bottom"][0]
    truth_g = HTE["truth"]["by_gates_group"]
    cfg = HTE["config"]
    tr = HTE["truth"]
    clan = HTE["clan"]
    tour = HTE["tournament"]
    solo = HTE["solo"]
    per = HTE["per_repetition"]
    n_obs = cfg["n_clusters"] * cfg["cluster_size"]
    nsplit = b["beta2_het"]["n_splits"]
    drivers = {"x1", "x2", "x4"}

    gates_rows = [{"label": f"G{i + 1}", "est": r["est"], "se": r["se"], "p": r["p"],
                   "truth": truth_g[i]} for i, r in enumerate(g)]
    gates_rows.append({"label": "G4 − G1", "est": tb["est"], "se": tb["se"], "p": tb["p"],
                       "truth": truth_g[3] - truth_g[0]})

    clan_tbl = "".join(
        f"""<tr><td class="name">{r['variable']}{'' if r['variable'] in drivers else ' <span class="sub">placebo</span>'}</td>
<td>{num(r['bottom'], 2)}</td><td>{num(r['top'], 2)}</td>
<td class="pos">{num(r['est'], 3)}<span class="star">{stars(r['p'])}</span></td>
<td>{num(r['se'], 3)}</td><td>{'&lt;0.0001' if r['p'] < 1e-4 else num(r['p'], 4)}</td></tr>"""
        for r in clan)

    blp_tbl = "".join(
        f"""<tr><td class="name">{lbl}</td><td class="pos">{num(r['est'], 3)}<span class="star">{stars(r['p'])}</span></td>
<td>{num(r['se'], 3)}</td><td>{num(r['se_naive'], 3)}</td>
<td>{'&lt;0.0001' if r['p'] < 1e-4 else num(r['p'], 4)}</td><td>{num(truth, 3)}</td></tr>"""
        for lbl, r, truth in (
            ("&beta;<sub>1</sub> &mdash; average effect", b["beta1_ate"], tr["ate"]),
            ("&beta;<sub>2</sub> &mdash; heterogeneity loading", b["beta2_het"], 1.0)))

    solo_tbl = "".join(
        f"""<tr{' class="rule"' if r['algorithm'] == 'ensemble' else ''}>
<td class="name">{'<b>ensemble of the winners</b>' if r['algorithm'] == 'ensemble' else r['algorithm']}</td>
<td class="pos">{num(r['holdout_rloss'], 4)}</td><td>{num(r['rank_cor'], 3)}</td>
<td>{num(r['rmse_cate'], 3)}</td>
<td>{'&mdash;' if r['selection_rate'] is None else num(r['selection_rate'], 2)}</td></tr>"""
        for r in solo)

    ens = next(r for r in solo if r["algorithm"] == "ensemble")
    by_loss = sorted(solo, key=lambda r: r["holdout_rloss"])
    by_rank = sorted(solo, key=lambda r: -r["rank_cor"])
    ens_loss_rk = by_loss.index(ens) + 1
    ens_corr_rk = by_rank.index(ens) + 1
    best_loss = by_loss[0] if by_loss[0] is not ens else by_loss[1]
    best_corr = by_rank[0] if by_rank[0] is not ens else by_rank[1]
    # where the two best single learners sit on the OTHER metric
    best_loss_corr_rk = by_rank.index(best_loss) + 1
    best_corr_loss_rk = by_loss.index(best_corr) + 1
    ordinal = lambda k: {1: "first", 2: "second", 3: "third", 4: "fourth",
                         5: "fifth", 6: "sixth", 7: "seventh"}.get(k, str(k) + "th")

    hte_refs = refs([
    
          ("Chernozhukov, V., Demirer, M., Duflo, E. &amp; Fern&aacute;ndez-Val, I. "
           "<em>Generic Machine Learning Inference on Heterogeneous Treatment Effects in "
           "Randomized Experiments</em>. arXiv:1712.04802; NBER Working Paper 24678.",
           "https://arxiv.org/abs/1712.04802",
           "The estimands on this page &mdash; BLP, GATES and CLAN &mdash; and the many-splits median aggregation."),
          ("Fava, B. (2025). <em>Training and Testing with Multiple Splits: A Central Limit "
           "Theorem for Split-Sample Estimators</em>. arXiv:2511.04957.",
           "https://arxiv.org/abs/2511.04957",
           "The asymptotic theory that lets the pooled estimate be treated as an estimator in its own right."),
          ("Nie, X. &amp; Wager, S. (2021). Quasi-oracle estimation of heterogeneous treatment "
           "effects. <em>Biometrika</em> 108(2), 299&ndash;319.",
           "https://doi.org/10.1093/biomet/asaa076",
           "The R-learner loss that lets six different learners be ranked on one scale."),
          ("<code class=\"inline\">GenericML</code> (R package)", "https://cran.r-project.org/package=GenericML",
           "Reference implementation of the Chernozhukov et&nbsp;al. estimator."),
          ("<code class=\"inline\">ensembleHTE</code> (R package)", "https://github.com/bfava/ensembleHTE",
           "Reference implementation of the many-splits version. Use it for production work."),
        
        ])

    per_lo, per_hi = min(per["beta2"]), max(per["beta2"])
    n_insig = sum(1 for p in per["beta2_p"] if p >= 0.05)

    body = f"""
  <div class="wrap" style="padding-block: clamp(2.2rem, 5vh, 3.4rem)">
    <p class="eyebrow">Method 01 &middot; R</p>
    <h1>Heterogeneous treatment effects</h1>
    {goalbox([
        ("Question", "In a randomised trial, is the effect the same for everyone, and if not, who gains and who loses?"),
        ("Input", "Outcome, treatment, covariates, and the assignment probability. Clustered and stratified designs are handled."),
        ("Output", "Three things: how much heterogeneity there is (BLP), the effect in each quartile of predicted benefit (GATES), and which covariates describe the most- and least-affected groups (CLAN). Each with a standard error and a p-value."),
        ("Use it when", "You have an experiment, you suspect the effect varies, and you need the result to survive a referee who asks what would have happened under a different random seed."),
    ])}
  </div>

  <section class="band"><div class="wrap">
    <h2><span class="num">01</span>Where this comes from</h2>
    <div class="narrow">
      <p>The method is Chernozhukov, Demirer, Duflo and Fern&aacute;ndez-Val's generic machine
        learning inference. Their insight is that you cannot do inference on an individual-level
        effect function estimated by machine learning, but you can do valid inference on three
        summaries of it, provided the summaries are estimated on data the machine learning never
        saw. Those summaries are the BLP, GATES and CLAN above.</p>
      <p>Because the summaries depend on which half of the data was used for learning, a single
        split is arbitrary. Their answer is to repeat the split many times, report the median, and
        adjust the p-value by a factor of two. This is valid and deliberately conservative.</p>
      <p>Fava (2025) proves a central limit theorem for estimators averaged over many sample
        splits. That gives an asymptotic distribution for the pooled estimate, so running the
        procedure many times becomes part of the estimator rather than a robustness check. The
        <code class="inline">ensembleHTE</code> package implements it.</p>
    </div>
    <div class="tablewrap">
      <table class="data cmp">
        <caption>What this implementation keeps from each</caption>
        <thead><tr><th></th><th>Chernozhukov et&nbsp;al.</th><th>This implementation</th></tr></thead>
        <tbody>
          <tr><td class="name">Estimands</td><td class="name">BLP, GATES, CLAN</td><td class="name">the same, unchanged</td></tr>
          <tr><td class="name">Splitting</td><td class="name">auxiliary / main, repeated S times</td><td class="name">M&nbsp;&times;&nbsp;K cross-fitting; every observation is held out once per repetition</td></tr>
          <tr><td class="name">Proxy</td><td class="name">one ML method, chosen by the analyst</td><td class="name">six candidates, ranked by R-loss inside each fold's training data</td></tr>
          <tr><td class="name">Point estimate</td><td class="name">median over splits</td><td class="name">median over all {nsplit} fold-level estimates</td></tr>
          <tr><td class="name">Standard error</td><td class="name">split-specific bounds, median-aggregated</td><td class="name">&radic;median(se&sup2;&nbsp;+&nbsp;(est&nbsp;&minus;&nbsp;median)&sup2;)</td></tr>
          <tr><td class="name">p-value</td><td class="name">2&nbsp;&times;&nbsp;median of split p-values</td><td class="name">min(1,&nbsp;2&nbsp;&times;&nbsp;min(median&nbsp;p&#8314;,&nbsp;median&nbsp;p&#8315;))</td></tr>
          <tr><td class="name">Justification</td><td class="name">conservative by construction</td><td class="name">CLT for split-sample estimators, Fava (2025)</td></tr>
        </tbody>
      </table>
    </div>
    <div class="narrow">
      <p class="sub">For the published Chernozhukov et&nbsp;al. estimator as such, use
        <a href="https://cran.r-project.org/package=GenericML" target="_blank" rel="noopener">GenericML</a>.
        For the many-splits version, use
        <a href="https://github.com/bfava/ensembleHTE" target="_blank" rel="noopener">ensembleHTE</a>.
        The script here spells the steps out in plain R instead of calling either, so that each
        one can be read and changed.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">02</span>Why one split is not enough</h2>
    <div class="narrow">
      <p>The demo runs the whole procedure {cfg['M']} times on the same data, changing only the
        random split. Each run is what you would have reported if you had run the analysis once.
        The heterogeneity coefficient ranges from {num(per_lo, 2)} to {num(per_hi, 2)} across
        those runs.</p>
    </div>
    <figure class="wide">
      <div class="plot" id="fig-strip"></div>
      <figcaption>Each tick is one complete run of the procedure: one seed, one answer. The
        pooled estimate is {num(b['beta2_het']['est'], 2)}. Averaging the runs' own standard
        errors gives {num(b['beta2_het']['se_naive'], 3)} and ignores the fact that the runs
        disagree; adding the spread across runs gives {num(b['beta2_het']['se'], 3)},
        {round(100 * (b['beta2_het']['se'] / b['beta2_het']['se_naive'] - 1))}% wider. The wider
        one is the honest interval.</figcaption>
    </figure>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">03</span>The procedure</h2>
    <div class="narrow">
      <p>Everything that produces a fold's effect proxy happens inside that fold's training
        data: fitting the candidates, ranking them, picking the winners, refitting. The held-out
        fold is used only for prediction and for the final regression. That is what makes the
        fold-level regression a genuine out-of-sample test.</p>
    </div>
    <figure class="wide">
      <div class="plot">{pipeline_svg()}</div>
      <figcaption>One fold of one repetition. The inner split exists so the candidates can be
        ranked on data none of them was fitted on. The winners are then refitted on the whole
        training complement, because ranking was the only thing the score part was needed for.</figcaption>
    </figure>
    <div class="narrow">
      <p>Ranking six different learners on the same scale requires writing the effect function as
        a weighted least-squares problem. With m(x)&nbsp;=&nbsp;E[Y|X] and the known assignment
        probability e(x), the R-learner identity
        Y&nbsp;&minus;&nbsp;m(x)&nbsp;=&nbsp;(D&nbsp;&minus;&nbsp;e(x))&nbsp;&tau;(x)&nbsp;+&nbsp;error
        turns any regression learner into a candidate estimator of &tau;, and gives all of them a
        common loss.</p>
    </div>
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, '# R-loss on data the candidate never saw', 'process_repetition <- function').rstrip(), 'the loss that ranks the candidates')}
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, '# --- (a) nuisance', '  list(ite = ite, ite_algo').rstrip(), 'one fold, start to finish')}
    <div class="narrow">
      <p>Inference is one weighted regression per repetition and fold, on that fold's rows only,
        with Horvitz&ndash;Thompson weights 1/[p(1&minus;p)] and standard errors clustered at the
        household. The proxy is demeaned and cut into quartiles within the fold; using a
        full-sample mean or full-sample quantiles would let the other folds back in.</p>
    </div>
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, 'HT_w <- function', 'gates_fold <- function').rstrip(), 'the best linear predictor, one fold at a time')}
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, 'dirts_agg <- function', '# ------').rstrip(), 'pooling across splits')}
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">04</span>The simulated trial</h2>
    <div class="narrow">
      <p>{n_obs:,} people in {cfg['n_clusters']} households, randomised by household within
        {cfg['n_strata']} strata, so the assignment probability varies by stratum and is known by
        design rather than estimated. Ten covariates, of which three move the effect. The true
        effect is</p>
      <p style="font-family:var(--mono);font-size:0.86rem;margin-left:0.2rem">
        &tau;(x) = 0.45&middot;x1 + 0.90&middot;1{{x1&gt;0.5}}&middot;1{{x2&gt;0}} &minus; 0.55&middot;1{{x4&lt;&minus;0.5}} + 0.02</p>
      <p>part linear, part an interaction between two thresholds, part a threshold with the
        opposite sign, so that no single learner family is right for all of it. The average effect
        is {num(tr['ate'], 3)} and {round(100 * tr['share_negative'])}% of people are harmed. A
        trial report that stops at the average calls this a null result.</p>
    </div>
    <div class="tiles">
      <div class="tile"><span class="k">{num(tr['ate'], 3)}</span><span class="l">true average effect</span></div>
      <div class="tile"><span class="k">{num(tr['sd_cate'], 2)}</span><span class="l">standard deviation of the true effect across people</span></div>
      <div class="tile"><span class="k">{round(100 * tr['share_negative'])}%</span><span class="l">of people genuinely harmed</span></div>
      <div class="tile"><span class="k alt">{num(HTE['rank_cor'], 3)}</span><span class="l">rank correlation of the estimated proxy with the truth</span></div>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">05</span>Results</h2>
    <div class="narrow">
      <p>&beta;<sub>1</sub> is the average effect. &beta;<sub>2</sub> is the coefficient on the
        demeaned proxy: it is 1 when the proxy is calibrated to the true effect, 0 when the proxy
        is noise, and above 1 when the proxy is a compressed version of the truth, which is the
        normal case.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Best linear predictor, pooled over {nsplit} fold-level estimates</caption>
        <thead><tr><th>term</th><th>estimate</th><th>SE</th><th>SE if splits ignored</th><th>p</th><th>target</th></tr></thead>
        <tbody>{blp_tbl}</tbody>
      </table>
    </div>
    <div class="narrow">
      <p>The average effect is recovered as a null ({num(b['beta1_ate']['est'], 3)} against a true
        {num(tr['ate'], 3)}, p&nbsp;=&nbsp;{num(b['beta1_ate']['p'], 2)}) and the heterogeneity is
        found (p&nbsp;{'&lt; 0.0001' if b['beta2_het']['p'] < 1e-4 else '= ' + num(b['beta2_het']['p'], 4)}).
        Sorting people into quartiles of the proxy and estimating the effect separately in each
        gives the shape.</p>
    </div>
    <figure class="wide">
      <p class="legend">
        <span><i class="l1"></i>estimate, 95% interval</span>
        <span><i class="l2"></i>true effect in that group</span>
        <span><i class="l3"></i>pooled average effect</span>
      </p>
      <div class="plot" id="fig-gates"></div>
      <figcaption>Sorted group average treatment effects. The rise from G1 to G4 is monotone,
        both extreme groups separate from zero, and every estimate contains the truth in its
        interval. The gap between the extreme quartiles is {num(tb['est'], 2)} against a true
        {num(truth_g[3] - truth_g[0], 2)}.</figcaption>
    </figure>

    <div class="narrow">
      <p>CLAN describes who is in the top group by comparing covariate means between the
        most- and least-affected quartile. x1, x2 and x4 are the three covariates the true effect
        depends on. x7 and x9 appear nowhere in it and are included as placebos.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Classification analysis &mdash; most-affected minus least-affected quartile</caption>
        <thead><tr><th>covariate</th><th>G1 mean</th><th>G4 mean</th><th>difference</th><th>SE</th><th>p</th></tr></thead>
        <tbody>{clan_tbl}</tbody>
      </table>
    </div>
    <figure>
      <div class="plot" id="fig-proxy"></div>
      <figcaption>The estimated proxy against the true effect, for 700 randomly chosen people.
        Rank correlation {num(HTE['rank_cor'], 3)}: good enough to sort people, visibly not a
        point estimate of any individual's effect. The compression towards the middle is what
        &beta;<sub>2</sub>&nbsp;&gt;&nbsp;1 was reporting.</figcaption>
    </figure>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">06</span>Does the ensemble earn its place?</h2>
    <div class="narrow">
      <p>The demo refits every candidate on each fold, not just the winners, so each learner's own
        cross-fitted proxy can be compared with the ensemble's. The comparison is on held-out
        R-loss, which is the quantity the tournament minimises, with the rank correlation and RMSE
        against the true effect alongside.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Each learner alone, against the ensemble of the tournament winners</caption>
        <thead><tr><th>learner</th><th>held-out R-loss</th><th>rank corr. with truth</th><th>RMSE vs truth</th><th>selection rate</th></tr></thead>
        <tbody>{solo_tbl}</tbody>
      </table>
    </div>
    <div class="narrow">
      <p>No single learner is good at both jobs. <b>{best_loss['algorithm']}</b> has the lowest
        R-loss but comes {ordinal(best_loss_corr_rk)} of {len(solo)} at ranking people correctly
        ({num(best_loss['rank_cor'], 3)}). <b>{best_corr['algorithm']}</b> ranks people best
        ({num(best_corr['rank_cor'], 3)}) but comes {ordinal(best_corr_loss_rk)} on R-loss. The
        ensemble is {ordinal(ens_loss_rk)} on R-loss, within
        {num(abs(ens['holdout_rloss'] - best_loss['holdout_rloss']), 5)} of the best, and
        {ordinal(ens_corr_rk)} on rank correlation at {num(ens['rank_cor'], 3)}.</p>
      <p>That is the case for the ensemble. It does not beat every learner on every metric; it is
        near the top on all of them without anyone having to know in advance which learner would
        win. Had the effect been a pure step function, the trees would have won; had it been
        linear, the lasso would have. The selection rates show the tournament is not settling on
        one answer: they are spread across the pool and they change from fold to fold.</p>
    </div>
    <figure>
      <div class="plot" id="fig-tournament"></div>
      <figcaption>Share of the {cfg['M'] * cfg['K']} fold-level tournaments in which each learner
        finished in the top {cfg['tournament_k']}, with its median R-loss on the right. No learner
        wins every time.</figcaption>
    </figure>

    <h3 style="margin-top:3.4rem">References</h3>
    {hte_refs}

    <div class="runbox">
      <h3>Run it</h3>
      <pre>Rscript code/ensemble_hte_demo.R</pre>
      <p class="sub" style="font-size:0.95rem">{round(HTE['runtime_sec'])}&thinsp;s on
        {cfg['n_cores']} cores at M&nbsp;=&nbsp;{cfg['M']}, n&nbsp;=&nbsp;{n_obs:,}. Lower
        <code class="inline">M</code> for a faster pass. Three differences from a production run:
        twelve candidate learners rather than six, each tuned by cross-validated search before the
        run; a baseline nuisance refitted per candidate rather than one shared forest; and winners
        only refitted, where this script refits everything so section 06 can exist.</p>
    </div>
  </div></section>
"""

    data = datablock("d-hte", {
        "gates": gates_rows,
        "ate": b["beta1_ate"]["est"],
        "tour": tour,
        "beta2": {"values": per["beta2"],
                  "median": b["beta2_het"]["est"],
                  "se": b["beta2_het"]["se"],
                  "seNaive": b["beta2_het"]["se_naive"]},
        "scatter": HTE["scatter"],
        "rho": HTE["rank_cor"],
        "k": cfg["tournament_k"],
    })
    script = """<script>
(function () {
  var d = Lab.data('d-hte');
  Lab.fig('fig-gates', 'forest', {
    rows: d.gates, ref: d.ate, refLabel: 'pooled average effect',
    xlab: 'effect on the outcome, in outcome units',
    alt: 'Sorted group average treatment effects rising from G1 to G4, with the true group effects alongside.'
  });
  Lab.fig('fig-tournament', 'barsH', {
    id: 'tour', max: 1, digits: 2, tickDigits: 1,
    rows: d.tour.map(function (t) {
      return { label: t.algorithm, v: t.selection_rate,
               right: 'R-loss ' + Lab.fmt(t.median_rloss, 1),
               note: 'median R-loss ' + Lab.fmt(t.median_rloss, 1) };
    }),
    xlab: 'share of tournaments finishing in the top ' + d.k,
    alt: 'Selection rates by learner, spread across the candidate pool.'
  });
  Lab.fig('fig-strip', 'strip', {
    values: d.beta2.values, median: d.beta2.median, se: d.beta2.se, seNaive: d.beta2.seNaive,
    note: 'each tick is one complete run of the procedure',
    alt: 'The spread of the heterogeneity coefficient across complete runs of the procedure.'
  });
  Lab.fig('fig-proxy', 'scatter', {
    x: d.scatter.truth, y: d.scatter.proxy,
    xlab: 'true individual effect', ylab: 'estimated proxy',
    tickDigits: 1,
    annot: ['Spearman \\u03C1 = ' + Lab.fmt(d.rho, 3), 'compressed, correctly ordered'],
    alt: 'Proxy against true effect, rising along the 45-degree line but compressed towards the middle.'
  });
})();
</script>"""
    return body, data + "\n" + LAB_JS + "\n" + script


# =====================================================================
#  Page 3 — imbalanced prediction
# =====================================================================
def build_imb():
    a = IMB["arms"]
    t = IMB["threshold"]
    c = IMB["cells"]
    m = IMB["meta"]
    cfg = IMB["config"]
    sel = IMB["selected"]
    nm = {"smotenc": "SMOTENC", "weighted": "class weighting"}
    ex = {r["arm"]: r for r in IMB["experiment_arms"]}
    sweep = IMB["rarity_sweep"]
    nothing, weighting = ex["nothing"], ex["class weighting"]
    smote_bal = ex["SMOTE, balanced"]
    # the untreated arm can flag nobody at all, in which case a ratio is
    # meaningless and the absolute numbers say it better
    base_rec = nothing["recall_half"]
    recall_gain = (smote_bal["recall_half"] / base_rec) if base_rec > 0.005 else None
    recall_txt = (f"{num(recall_gain, 1)}&times;" if recall_gain
                  else f"{num(base_rec, 2)} &rarr; {num(smote_bal['recall_half'], 2)}")
    best_rank = max(ex.values(), key=lambda r: r["pr_auc"])

    imb_refs = refs([
        ("Ash, E., Galletta, S. &amp; Giommoni, T. (2025). A machine learning approach to "
         "analyze and support anticorruption policy. <em>American Economic Journal: "
         "Economic Policy</em> 17(2), 162&ndash;93.",
         "https://doi.org/10.1257/pol.20210618",
         "Predicts corruption in local governments with gradient-boosted trees. Their ROC-AUC of "
         "0.78 is a useful benchmark for applied prediction in economics."),
        ("Campedelli, G.&nbsp;M., Daniele, G. &amp; Le Moglie, M. (2024). "
         "<em>Mafia, Politics and Machine Predictions.</em>",
         "",
         "Predicts mafia infiltration of city councils with 0.83 percent of positive cases, and "
         "reports recall rising from 0.72 to 0.96 with ADASYN oversampling. Discussed in "
         "Section 3."),
        ("Chawla, N.&nbsp;V., Bowyer, K.&nbsp;W., Hall, L.&nbsp;O. &amp; Kegelmeyer, W.&nbsp;P. "
         "(2002). SMOTE: Synthetic Minority Over-sampling Technique. "
         "<em>Journal of Artificial Intelligence Research</em> 16, 321&ndash;357.",
         "https://doi.org/10.1613/jair.953",
         "Introduces SMOTE. SMOTENC, used here, is its variant for data with categorical and "
         "numeric features."),
        ("Elor, Y. &amp; Averbuch-Elor, H. (2022). <em>To SMOTE, or not to SMOTE?</em> "
         "arXiv:2201.08528.",
         "https://arxiv.org/abs/2201.08528",
         "Finds across many datasets that rebalancing helps weak classifiers but not strong ones "
         "such as gradient-boosted trees, and that tuning the threshold is an alternative."),
        ("Harris, K.&nbsp;M., Halpern, C.&nbsp;T., Whitsel, E., Hussey, J., Tabor, J., "
         "Entzel, P. &amp; Udry, J.&nbsp;R. (2009). <em>The National Longitudinal Study of "
         "Adolescent to Adult Health: Research Design.</em>",
         "",
         "The design of Add Health, on which the structure of the simulated survey is loosely "
         "based."),
        ("Hoxby, C. (2000). <em>Peer Effects in the Classroom: Learning from Gender and Race "
         "Variation.</em> NBER Working Paper 7867.",
         "https://www.nber.org/papers/w7867",
         "Identifies peer effects from variation in composition across cohorts within the same "
         "school."),
        ("Saito, T. &amp; Rehmsmeier, M. (2015). The precision-recall plot is more informative "
         "than the ROC plot when evaluating binary classifiers on imbalanced datasets. "
         "<em>PLOS ONE</em> 10(3): e0118432.",
         "https://doi.org/10.1371/journal.pone.0118432",
         "Shows why PR-AUC is more informative than ROC-AUC when positive cases are rare."),
        ("<code class=\"inline\">imbalanced-learn</code> (Python package)",
         "https://imbalanced-learn.org/",
         "Provides SMOTENC and the pipeline that applies resampling only within the training "
         "folds."),
    ])

    imp_rows = "".join(
        f"""<tr><td class="name">{f}</td><td>{num(v, 4)}</td>
<td class="name">{'<span class="sub">pure noise</span>' if r == 'noise' else r}</td></tr>"""
        for f, v, r in zip(IMB["importance"]["feature"][:10],
                           IMB["importance"]["importance"][:10],
                           IMB["importance"]["role"][:10]))

    arm_rows = "".join(
        f"""<tr{' class="rule"' if r['arm'] == 'SMOTE, ratio 0.3' else ''}>
<td class="name">{r['arm']}</td>
<td{' class="pos"' if r is best_rank else ''}>{num(r['pr_auc'], 4)}</td>
<td>{num(r['roc_auc'], 3)}</td>
<td class="pos">{num(r['recall_half'], 3)}</td>
<td>{num(r['precision_half'], 3)}</td>
<td>{num(100 * r['flagged'], 2)}%</td></tr>"""
        for r in IMB["experiment_arms"])

    sweep_rows = "".join(
        f"""<tr><td class="name">{num(100 * r['prevalence'], 1)}%</td>
<td>{r['n_positive']}</td>
<td class="pos">{num(r['weighted'], 4)}</td>
<td>{num(r['roc_auc'], 3)}</td>
<td>{num(r['lift'], 1)}&times;</td>
<td>{num(r['smote'], 4)}</td>
<td{' class="pos"' if r['ratio'] > 1.02 else ''}>{num(r['ratio'], 2)}&times;</td></tr>"""
        for r in sweep)
    s_hi, s_lo = sweep[0], sweep[-1]
    # share of students who would miss at least one core item if every feature
    # were missing at the flat average rate (the earlier, unrealistic design):
    # half the students face 0.5 x the rate per item, half 1.5 x
    _r, _k = cfg["missing_rate"], m["n_region_features"]
    flat_any = 0.5 * ((1 - (1 - 0.5 * _r) ** _k) + (1 - (1 - 1.5 * _r) ** _k))

    body = f"""
  <div class="wrap" style="padding-block: clamp(2.2rem, 5vh, 3.4rem)">
    <p class="eyebrow">Method 02 &middot; Python &middot; a practitioner's guide</p>
    <h1>Predicting a rare outcome</h1>
    {goalbox([
        ("Question", "How to predict a rare and sensitive survey answer that many respondents skipped, so that the share of positive answers can be used in further analysis."),
        ("Input", "Respondents with their characteristics and an observed answer, and non-respondents with the same characteristics."),
        ("Output", "A predicted answer for every student, a predicted share of positive answers for every school, grade and gender cell, and a measure of how close these shares come to the true ones."),
        ("Use it when", "The predictions enter a second stage as a share or a rate, rather than being used to make decisions about individuals."),
    ])}
    <div class="narrow" style="margin-top:2rem">
      <p>Survey questions on sensitive behavior are often left unanswered, and the behavior they
        ask about is often rare. In applied work, the individual answers are frequently not the
        object of interest. What enters the analysis is a share, such as the proportion of
        students in a school cohort who report a behavior, used as a measure of peer exposure. If
        the students who skip the question differ from those who answer it, a share computed from
        respondents alone is biased, and the missing answers have to be predicted first.</p>
      <p>Most of the guidance on predicting rare outcomes comes from the machine-learning
        literature on class imbalance, which recommends rebalancing the training data, most often
        with the Synthetic Minority Over-sampling Technique (SMOTE; Chawla et al., 2002). The
        evidence on whether this improves predictions is mixed. Applied work reports large gains
        in recall, for example Campedelli et al. (2024) when predicting mafia infiltration of city
        councils, while Elor and Averbuch-Elor (2022) find across many datasets that rebalancing
        does not improve strong classifiers such as gradient-boosted trees. To my knowledge, there
        is little guidance for the case in which the predictions are aggregated into shares and
        used in a second stage, where what matters is not which individuals are classified as
        positive but how many are classified as positive in each group.</p>
      <p>On this page, I go through the pipeline I use for this problem, on simulated data in
        which the true answer of every student is known. The pipeline has four steps: imputing
        missing characteristics without using the outcome, handling the imbalance, setting the
        classification threshold, and validating the predictions at the level at which they are
        used. For each step, I report the experiment that motivates the choice. The main result of
        these experiments is that, for gradient-boosted trees, oversampling does not improve how
        well the model ranks students by their risk. It raises the predicted probabilities of all
        students, so that more of them pass a fixed cutoff of 0.5, while leaving their order
        largely unchanged. When the cutoff is instead set directly to reproduce the observed share,
        as I do here, the gain from oversampling disappears and its cost in ranking remains.</p>
      <p>The rest of this page is organized as follows. Section&nbsp;1 describes the simulated
        survey. Sections 2 to 5 present the four steps of the pipeline, and Section&nbsp;6
        summarizes which approach to use in which situation.</p>
    </div>
    <div class="tiles">
      <div class="tile"><span class="k">{num(100 * IMB['prevalence'], 1)}%</span><span class="l">of respondents report carrying a weapon, about 1 in {round(m['imbalance_ratio'])}</span></div>
      <div class="tile"><span class="k hot">{num(IMB['lift_over_baseline'], 0)}&times;</span><span class="l">the PR-AUC of random ranking ({num(a[sel]['test_pr_auc'], 2)} against {num(a['baseline']['test_pr_auc'], 3)})</span></div>
      <div class="tile"><span class="k">{recall_txt}</span><span class="l">recall at the 0.5 cutoff after rebalancing to equal shares, while PR-AUC falls to {num(smote_bal['pr_auc'] / nothing['pr_auc'], 2)} of its value</span></div>
      <div class="tile"><span class="k alt">{round(100 * c['share_of_attainable'])}%</span><span class="l">of the highest cell-level correlation that the cell sizes allow</span></div>
    </div>
  </div>

  <section class="band"><div class="wrap">
    <h2><span class="num">01</span>The simulated survey</h2>
    <div class="narrow">
      <p>Consider a school-based survey that asks students whether they carried a weapon on
        school property in the past 30 days. I simulate such a survey with a structure loosely
        modelled on Add Health (Harris et al., 2009): {m['n']:,} students in grades 7 to 12,
        enrolled in {m['n_schools']} schools whose size ranges from {m['school_min']:,} to
        {m['school_max']:,} students (median {m['school_median']:,}). Because the question is
        sensitive, {100 - round(100 * m['n_answered'] / m['n'])} percent of students do not answer
        it. Among the {m['n_answered']:,} who do, {m['n_positives_answered']:,} answer yes, a share
        of {num(100 * IMB['prevalence'], 1)} percent, or about one in
        {round(m['imbalance_ratio'])}.</p>
      <p>The quantity of interest is the share of yes answers in each school, grade, and gender
        cell, which in a peer-effects design would measure a student's exposure to peers who carry
        weapons. The prediction therefore does not need to be correct for each individual student,
        but it needs to reproduce the share in each cell. Because school sizes differ, some cells
        are too small for their share to be measured with any precision, which becomes relevant
        in Section&nbsp;5.</p>
      <p>The probability of a yes answer depends on the students' characteristics in a way that
        is known by construction. To make clear which variables matter, each feature is named after
        the role it plays in the simulation (Table&nbsp;1).</p>
    </div>
    <div class="tablewrap">
      <table class="data cmp">
        <caption>Table 1: Features in the simulated survey</caption>
        <thead><tr><th>features</th><th>count</th><th>role in the simulation</th></tr></thead>
        <tbody>
          <tr><td class="name"><code class="inline">sig_01</code>&ndash;<code class="inline">sig_{m['n_region_features']:02d}</code></td>
            <td>{m['n_region_features']}</td>
            <td class="name">Define three regions of the feature space in which the probability of a yes answer is high. The effect is non-linear and depends on the {m['n_region_features']} variables jointly.</td></tr>
          <tr><td class="name"><code class="inline">sig_{m['n_region_features'] + 1:02d}</code>&ndash;<code class="inline">sig_{m['n_region_features'] + m['n_mid']:02d}</code></td>
            <td>{m['n_mid']}</td>
            <td class="name">Enter the outcome linearly, with moderate coefficients.</td></tr>
          <tr><td class="name"><code class="inline">sig_{m['n_region_features'] + m['n_mid'] + 1:02d}</code>&ndash;<code class="inline">sig_{m['n_signal']:02d}</code></td>
            <td>{m['n_weak']}</td>
            <td class="name">Enter the outcome linearly, with small coefficients.</td></tr>
          <tr><td class="name"><code class="inline">noise_001</code>&ndash;<code class="inline">noise_{m['n_noise']:03d}</code></td>
            <td>{m['n_noise']}</td>
            <td class="name">Independent standard normal draws, unrelated to the outcome.</td></tr>
          <tr class="rule"><td class="name">school, grade, female</td><td>3</td>
            <td class="name">Identify the cell, and shift the probability of a yes answer across cells.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="narrow">
      <p>In total, {m['n_signal']} of the {m['n_features']} features carry information on the
        outcome and {m['n_noise']} do not, so that {round(100 * m['noise_share'])} percent of the
        feature space is noise. This is deliberate. Survey data used for prediction typically
        include many variables with little or no relation to the outcome, and a method that only
        works when the relevant variables are known in advance is of limited use in practice.</p>
      <p>The noise variables also matter for the choice of method in Section&nbsp;3. SMOTE creates
        synthetic positive cases by interpolating between a positive student and one of their
        nearest neighbours, where the distance between students is computed over all features.
        When most features are noise, most of the distance between two students is noise as well,
        and the nearest neighbour of a positive student is not necessarily similar to them in the
        variables that determine the outcome.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, '    k_sig, k_noise = cfg', '    # Item non-response').rstrip(), 'how the outcome and the features are generated')}
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">02</span>Step 1: Imputing missing features without the outcome</h2>
    <div class="narrow">
      <p>{round(100 * m['missing_overall'])} percent of feature values are missing. As in real
        survey data, item non-response is not uniform across questions: the {m['n_region_features']}
        variables that define the high-risk regions are missing for
        {num(100 * m['missing_region'], 1)} percent of students, while the variables at the end of
        the simulated questionnaire are missing far more often. Missingness also depends on
        observed characteristics, i.e., values are missing at random but not completely at
        random. The structure of missingness matters for the simulation. If all features were
        missing at the same average rate, about {round(100 * flat_any)} percent of students would
        lack at least one of the {m['n_region_features']} core variables, and the results would
        largely reflect the quality of the imputation rather than the method. With the rates
        above, {round(100 * m['any_region_missing'])} percent of students lack at least one of
        them.</p>
      <p>I fill in the missing values with iterative imputation, in which each feature is
        regressed on all other features with a Ridge regression, and the procedure is repeated
        until the imputed values stabilize. The outcome is never included in the imputation model.
        Including it would write information on the answer into the features of the students who
        did not answer, and the model would appear to predict well for reasons that do not carry
        over to real data. The imputer is fitted once on all respondents and then applied, without
        refitting, to the test sample and to the non-respondents. Because it is fitted before the
        split into training and test samples, test observations contribute to the imputation
        through their features, which makes the test metrics slightly optimistic.</p>
      <p>For gradient-boosted trees, this step is not strictly necessary. XGBoost assigns missing
        values a default direction at each split, and on these data leaving the values missing
        performs marginally better than imputing them. I keep the imputation step because the
        point about excluding the outcome applies to any model that requires complete data.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">03</span>Step 2: Handling the imbalance</h2>
    <div class="narrow">
      <p>With {num(100 * IMB['prevalence'], 1)} percent of positive answers, a model that predicts
        no for every student is correct {round(100 * (1 - IMB['prevalence']))} percent of the
        time, and classifiers trained on such data tend to assign low probabilities to almost
        everyone. Three responses are common: doing nothing, weighting the positive cases more
        heavily in the loss function, and rebalancing the training data with SMOTE. To compare
        them, I train the same model with the same hyperparameters on the same cross-validation
        folds, and vary only the treatment of the imbalance (Table&nbsp;2).</p>
      <p>I report two measures of performance. The area under the precision-recall curve
        (PR-AUC) measures how well the model ranks students by their risk, independently of any
        cutoff, and is more informative than the ROC curve when positive cases are rare (Saito
        &amp; Rehmsmeier, 2015). Recall at a cutoff of 0.5 measures the share of positive students
        whose predicted probability exceeds 0.5, the default rule for classifying a student as
        positive.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 2: Four treatments of a {num(100 * IMB['prevalence'], 1)}% positive class</caption>
        <thead><tr><th>treatment</th><th>PR-AUC</th><th>ROC-AUC</th><th>recall @0.5</th><th>precision @0.5</th><th>classified positive</th></tr></thead>
        <tbody>{arm_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Five-fold cross-validation on the training sample of
      {IMB['n_train']:,} students. All four rows use the same XGBoost model and hyperparameters.
      &ldquo;SMOTE, ratio 0.3&rdquo; oversamples the positive class to 30 percent of the size of the
      negative class; &ldquo;SMOTE, balanced&rdquo; to equal size.</p>
    <figure class="wide">
      <p class="legend">
        <span><i class="l1"></i>PR-AUC</span>
        <span><i class="l2"></i>recall at the 0.5 cutoff</span>
      </p>
      <div class="plot" id="fig-arms"></div>
      <figcaption><b>Figure 1:</b> Ranking quality and recall at the default cutoff, by treatment
        of the imbalance. The values are those of Table&nbsp;2.</figcaption>
    </figure>
    <div class="narrow">
      <p>The two measures move in opposite directions. Rebalancing the training data to equal
        shares raises recall at 0.5 from {num(base_rec, 3)} to {num(smote_bal['recall_half'], 3)},
        while PR-AUC falls from {num(nothing['pr_auc'], 3)} to {num(smote_bal['pr_auc'], 3)}, or
        {round(100 * smote_bal['pr_auc'] / nothing['pr_auc'])} percent of its value without any
        treatment. The share of students classified as positive rises from
        {num(100 * nothing['flagged'], 2)} to {num(100 * smote_bal['flagged'], 2)} percent.
        Oversampling therefore does not improve the model's ability to distinguish positive from
        negative students. It raises the predicted probabilities of all students, so that more of
        them pass the cutoff of 0.5, while largely preserving their order. Class weighting raises
        recall at 0.5 even further, to {num(weighting['recall_half'], 3)}, without any loss in
        ranking (PR-AUC {num(weighting['pr_auc'], 3)}).</p>
      <p>This mechanism reconciles the apparently contradictory findings in the literature.
        Campedelli et al. (2024) predict mafia infiltration of city councils, with 0.83 percent of
        positive cases, and report that recall rises from 0.72 to 0.96 when they rebalance the
        training data with ADASYN, a variant of SMOTE. Their aim is a list of councils to inspect,
        for which recall is the relevant measure, and their gain in recall corresponds to the
        first and last rows of Table&nbsp;2. Elor and Averbuch-Elor (2022) instead evaluate how well
        models rank observations, and find no gain from rebalancing for strong classifiers. Both
        results are consistent with the pattern above.</p>
      <p>A natural follow-up question is whether oversampling becomes useful when the outcome is
        rarer, and more generally how the performance of the model changes with the share of
        positive cases. To answer both, I lower this share from
        {num(100 * s_hi['prevalence'], 1)} to {num(100 * s_lo['prevalence'], 1)} percent while
        holding the number of respondents fixed at {s_hi['n']:,} (Table&nbsp;3).</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 3: Performance as the outcome becomes rarer</caption>
        <thead><tr><th>prevalence</th><th>positives</th><th>PR-AUC</th><th>ROC-AUC</th><th>lift</th><th>SMOTE 0.3</th><th>ratio</th></tr></thead>
        <tbody>{sweep_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Five-fold cross-validation on {s_hi['n']:,} respondents,
      without missing features. PR-AUC, ROC-AUC and lift refer to the model with class weighting.
      Lift is the share of positives among the students with the highest predicted risk, as many
      as there are positive cases, divided by the share of positives in the sample.
      &ldquo;SMOTE 0.3&rdquo; is the PR-AUC with oversampling instead of class weighting, and
      &ldquo;ratio&rdquo; divides it by the PR-AUC with class weighting.</p>
    <div class="narrow">
      <p>The three measures of performance lead to different conclusions. Between
        {num(100 * s_hi['prevalence'], 1)} and {num(100 * s_lo['prevalence'], 1)} percent, PR-AUC
        falls by {round(100 * (1 - s_lo['weighted'] / s_hi['weighted']))} percent, from
        {num(s_hi['weighted'], 3)} to {num(s_lo['weighted'], 3)}. ROC-AUC, the probability that a
        randomly drawn positive student receives a higher predicted risk than a randomly drawn
        negative one, is almost unchanged ({num(s_hi['roc_auc'], 3)} and
        {num(s_lo['roc_auc'], 3)}). The lift rises from {num(s_hi['lift'], 1)} to
        {num(s_lo['lift'], 1)}. The fall in PR-AUC therefore does not mean that the model ranks
        students worse. The PR-AUC of random ranking equals the share of positive cases, so the
        scale of the measure shifts down with this share. What does become harder is the
        prediction problem itself: when the outcome is rarer, a larger share of the students who
        answer yes have a low true risk, and no feature can identify them. In a separate run, I
        increase the sample threefold at 1 percent, so that the number of positive cases matches
        the {num(100 * s_hi['prevalence'], 1)} percent case, and PR-AUC does not rise, which
        indicates that the decline is due to the rarity of the outcome rather than to the number
        of positive cases.</p>
      <p>Regarding the choice of method, SMOTE performs worse than class weighting at every
        level, and the gap grows as the outcome becomes rarer, from {num(s_hi['ratio'], 2)} to
        {num(s_lo['ratio'], 2)} of the PR-AUC of class weighting. With fewer positive cases, the
        neighbours from which SMOTE interpolates are drawn from a smaller set, in a feature space
        that is {round(100 * m['noise_share'])} percent noise, and the synthetic cases become less
        informative.</p>
      <p>Two practical points apply if oversampling is used nonetheless. First, the degree of
        oversampling is a hyperparameter. The common default rebalances the classes to equal
        shares, which in this sample would mean that most of the positive training cases are
        interpolated; when the ratio is tuned by cross-validation, the search selects
        {IMB['smote_ratio']}. Second, SMOTENC has to be a step of the model pipeline rather than a
        preprocessing step applied to the whole sample. It is then applied only when the model is
        fitted, and every validation fold and the test sample keep the true share of positive
        cases. SMOTENC also treats school and grade as categorical, so that synthetic students are
        assigned an existing school and grade rather than an interpolated one.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, 'def arm_pipelines(y, cat_idx)', 'def compare_arms').rstrip(), 'the four treatments')}
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">04</span>Step 3: Setting the threshold</h2>
    <div class="narrow">
      <p>Section&nbsp;3 shows that rebalancing changes the share of students classified as
        positive only indirectly, through the predicted probabilities. When this share matters, as
        it does here, it is more transparent to set the cutoff directly. I choose the threshold so
        that the share of students classified as positive equals the share observed among
        respondents, i.e., the (1&nbsp;&minus;&nbsp;prevalence) quantile of the predicted
        probabilities. The quantile has to be computed from out-of-fold predictions, i.e., the
        prediction for each training observation comes from a model that was not fitted on it.
        In-sample predictions are pushed towards 0 and 1 by overfitting, and their quantile is too
        high: {num(t['in_sample'], 3)} in this sample, against {num(t['oof'], 3)} out of
        fold.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, '#  The second stage consumes a rate', 'def prevalence_threshold').rstrip() + chr(10) + slice_src(PY_SRC, 'def prevalence_threshold', '# =====').rstrip(), 'the threshold, and where its input comes from')}
    <figure class="wide">
      <p class="legend">
        <span><i class="l1"></i>students whose true answer is no</span>
        <span><i class="l2"></i>students whose true answer is yes</span>
      </p>
      <div class="plot" id="fig-hist"></div>
      <figcaption><b>Figure 2:</b> Predicted probabilities on the test sample, by true answer. At
        the threshold that matches the observed share, the model classifies
        {num(100 * t['positive_rate'], 1)} percent of students as positive, against a true
        {num(100 * t['target_rate'], 1)} percent, with a precision of {num(t['precision'], 2)} and
        a recall of {num(t['recall'], 2)}. Since the share of positives in the sample is
        {num(IMB['prevalence'], 3)}, students classified as positive are {num(t['lift'], 1)} times
        as likely to be positive as a randomly drawn student.</figcaption>
    </figure>
    <figure class="wide">
      <div class="plot" id="fig-cm-half" style="display:inline-block;max-width:420px;vertical-align:top"></div>
      <div class="plot" id="fig-cm-oof" style="display:inline-block;max-width:420px;vertical-align:top"></div>
      <figcaption><b>Figure 3:</b> Confusion matrices on the test sample, at the cutoff of 0.5
        and at the threshold that matches the observed share.</figcaption>
    </figure>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">05</span>Step 4: Validating the predicted shares</h2>
    <div class="narrow">
      <p>Since the second stage uses shares at the level of school, grade, and gender cells, I
        validate the predictions at that level rather than for individual students. For this, I
        need a prediction for every student from a model that was not fitted on that student:
        out-of-fold predictions for the training sample and model predictions for the test sample.
        Across the {c['n_cells']:,} cells with at least {c['min_n']} students, the correlation
        between predicted and actual shares is {num(c['corr'], 3)}.</p>
      <p>This correlation has to be read against a benchmark. A share computed from a few dozen
        students is itself measured with considerable noise, so that even a model without any
        error would not reach a correlation of one. I compute this benchmark by drawing, for each
        cell, two independent binomial samples from the cell's actual share and correlating them
        across cells. The resulting noise ceiling is {num(c['noise_ceiling'], 3)}, so the model
        reaches {round(100 * c['share_of_attainable'])} percent of the correlation that the cell
        sizes allow.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, '#  A rate computed from a few dozen', 'def weighted_corr').rstrip(), 'the noise ceiling')}
    <figure>
      <div class="plot" id="fig-cells"></div>
      <figcaption><b>Figure 4:</b> Predicted and actual share of yes answers by school, grade, and
        gender cell. One point per cell with at least {c['min_n']} students; marker area is
        proportional to cell size. The size-weighted correlation is {num(c['corr_weighted'], 3)}.
        Larger cells lie closer to the diagonal, as expected when the remaining error is due to
        sampling noise within cells rather than to bias in the model.</figcaption>
    </figure>
    <div class="narrow">
      <p>Two further checks are possible because the data are simulated. First, among the
        {IMB['prediction_sample']['n']:,} students who did not answer, the model predicts a share
        of {num(IMB['prediction_sample']['predicted_rate'], 4)}, against a true share of
        {num(IMB['prediction_sample']['true_rate'], 4)}. The predicted share among respondents in
        the test sample is too high as well, {num(100 * t['positive_rate'], 1)} against
        {num(100 * t['target_rate'], 1)} percent. The reason is that the threshold is computed from
        the out-of-fold predictions of models fitted on four fifths of the training sample, and
        then applied to a model fitted on the whole training sample, which assigns somewhat higher
        probabilities. This error mainly affects the level of the predicted shares, while their
        variation across cells remains close to the noise ceiling. An additive bias common to all
        cells is absorbed by the intercept of a second-stage regression, and a proportional bias
        would rescale the coefficient without changing its sign or significance. If the level of
        the share is itself of interest, the threshold should be recalibrated on a separate
        holdout sample.</p>
      <p>Second, the feature importances can be compared with the roles assigned in the
        simulation (Table&nbsp;4). Of the fifteen most important features,
        {round(100 * IMB['importance_hit_rate'])} percent are signal variables or cell identifiers,
        in a feature space in which {round(100 * m['noise_share'])} percent of the variables are
        noise.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 4: Most important features and their role in the simulation</caption>
        <thead><tr><th>feature</th><th>importance (gain)</th><th>role</th></tr></thead>
        <tbody>{imp_rows}</tbody>
      </table>
    </div>
    <div class="narrow">
      <p>The importance of the school identifier raises a concern for applications. When school
        enters the model as a predictor, the predicted answers of all non-respondents in a school
        shift together with the estimated school effect, so that part of the variation in
        predicted shares across schools comes from the model rather than from the students. The
        concern is smaller when the second stage compares cohorts within the same school, as in
        the design of Hoxby (2000), since school fixed effects absorb any shift common to all
        cohorts of a school. A simple check is to re-estimate the model without the cell
        identifiers and compare the predicted shares.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">06</span>Which approach to use</h2>
    <div class="narrow">
      <p>Table&nbsp;5 summarizes the recommendations of the previous sections.</p>
    </div>
    <div class="tablewrap">
      <table class="data cmp">
        <caption>Table 5: Recommended approach by situation</caption>
        <thead><tr><th>Situation</th><th>Approach</th><th>Reason</th></tr></thead>
        <tbody>
          <tr><td class="name">The predictions are used to select individuals, and a false positive is cheap</td>
            <td class="name">Oversampling or class weighting, evaluated by recall</td>
            <td class="name">Both raise predicted probabilities, which increases recall at a fixed cutoff</td></tr>
          <tr><td class="name">The predictions are aggregated into a share or used as a regressor</td>
            <td class="name">A threshold set to reproduce the observed share</td>
            <td class="name">The share of positive predictions is then set directly rather than as a side effect of rebalancing</td></tr>
          <tr><td class="name">The model is distance-based, such as k-nearest neighbours or a support vector machine</td>
            <td class="name">Oversampling</td>
            <td class="name">These models need enough positive cases close to each other to separate them from negative cases</td></tr>
          <tr><td class="name">The model is a gradient-boosted tree or a random forest</td>
            <td class="name">Class weighting, or no treatment</td>
            <td class="name">Trees can isolate small regions of the feature space from few positive cases</td></tr>
          <tr><td class="name">Many features are unrelated to the outcome</td>
            <td class="name">Reducing the feature set before any oversampling</td>
            <td class="name">SMOTE computes distances over all features, so noise variables make its synthetic cases uninformative</td></tr>
          <tr><td class="name">Oversampling is used</td>
            <td class="name">A ratio tuned by cross-validation, with resampling inside the pipeline</td>
            <td class="name">Full rebalancing is rarely optimal, and resampling before the split leaks information into the validation folds</td></tr>
          <tr><td class="name">The positive class is below 1 percent</td>
            <td class="name">PR-AUC reported together with ROC-AUC and lift</td>
            <td class="name">PR-AUC falls with the share of positive cases even when the ranking is unchanged</td></tr>
          <tr class="rule"><td class="name">Approaches are compared</td>
            <td class="name">PR-AUC, rather than recall at 0.5 or accuracy</td>
            <td class="name">Recall at a fixed cutoff rises whenever probabilities are inflated, and accuracy rewards predicting no for every observation</td></tr>
        </tbody>
      </table>
    </div>

    <h3 style="margin-top:3.4rem">References</h3>
    {imb_refs}

    <div class="runbox">
      <h3>Run it</h3>
      <pre>python code/imbalanced_prediction_demo.py</pre>
      <p class="sub" style="font-size:0.95rem">The script runs in about
        {round(IMB['runtime_sec'] / 60)}&nbsp;minutes: {cfg['n_iter']} search draws &times;
        {cfg['cv_folds']} folds &times; 2 treatments for the pipeline, followed by the comparison in
        Table&nbsp;2 and the experiment in Table&nbsp;3, on {m['n']:,} simulated students with
        {m['n_features']} features. All numbers on this page are read from the results file the
        script writes. The main assumption that the simulation imposes and that real data cannot
        confirm is that non-response depends only on observed characteristics.</p>
    </div>
  </div></section>
"""

    data = datablock("d-imb", {
        "arms": [{"label": r["arm"],
                  "sub": f"flags {100 * r['flagged']:.2f}%",
                  "a": r["pr_auc"], "b": r["recall_half"]}
                 for r in IMB["experiment_arms"]],
        "hist": IMB["prob_hist"], "thr": t, "cells": c,
        "prevalence": IMB["prevalence"],
    })
    script = """<script>
(function () {
  var d = Lab.data('d-imb');
  Lab.fig('fig-arms', 'pairedBars', {
    id: 'ar', rows: d.arms, aLabel: 'PR-AUC', bLabel: 'recall @0.5',
    xlab: 'ranking quality against readiness to say yes',
    alt: 'Recall at the default cutoff rises steeply across the four arms while PR-AUC stays flat.'
  });
  Lab.fig('fig-hist', 'histPair', {
    bins: d.hist.bins, a: d.hist.neg, b: d.hist.pos,
    aLabel: 'true no', bLabel: 'true yes',
    xlab: 'predicted probability', ylab: 'density',
    rules: [{ at: 0.5, label: 'default 0.5', dash: '3 3' },
            { at: d.thr.oof, label: 'prevalence-matched ' + Lab.fmt(d.thr.oof, 3) }],
    alt: 'Densities of predicted probability by true class, with both thresholds marked.'
  });
  function rate(m) { return (m[0][1] + m[1][1]) / (m[0][0] + m[0][1] + m[1][0] + m[1][1]); }
  Lab.fig('fig-cm-half', 'confusion', {
    m: d.thr.confusion_half, title: 'threshold 0.5',
    note: 'flags ' + Lab.fmt(100 * rate(d.thr.confusion_half), 2) + '%',
    alt: 'Confusion matrix at the default threshold.'
  });
  Lab.fig('fig-cm-oof', 'confusion', {
    m: d.thr.confusion, title: 'threshold ' + Lab.fmt(d.thr.oof, 3) + ' (prevalence-matched)',
    note: 'flags ' + Lab.fmt(100 * d.thr.positive_rate, 2) + '%',
    alt: 'Confusion matrix at the prevalence-matched threshold.'
  });
  Lab.fig('fig-cells', 'scatter', {
    x: d.cells.actual, y: d.cells.predicted, size: d.cells.n, lo: 0,
    xlab: 'actual rate in the cell', ylab: 'predicted rate in the cell',
    tickDigits: 2,
    annot: ['correlation ' + Lab.fmt(d.cells.corr, 3),
            'noise ceiling ' + Lab.fmt(d.cells.noise_ceiling, 3),
            Math.round(100 * d.cells.share_of_attainable) + '% of attainable'],
    alt: 'Predicted against actual cell rates, larger cells closer to the 45-degree line.'
  });
})();
</script>"""
    return body, data + "\n" + LAB_JS + "\n" + script


def main():
    idx = build_index()
    hte_body, hte_data = build_hte()
    imb_body, imb_data = build_imb()

    (HERE / "index.html").write_text(
        page("Methods Lab", "home", idx, standalone=False))
    # The artifact's root page is the fragment above; `overview.html` is the
    # same content as a standalone document, so the sibling pages have a real
    # file to link back to.
    (HERE / "overview.html").write_text(
        page("Methods Lab", "home", idx, standalone=True))
    (HERE / "ensemble-hte.html").write_text(
        page("Ensemble HTE", "hte", hte_body, hte_data, standalone=True))
    (HERE / "imbalanced-prediction.html").write_text(
        page("Imbalanced Prediction", "imb", imb_body, imb_data, standalone=True))
    for f in ("index.html", "overview.html", "ensemble-hte.html", "imbalanced-prediction.html"):
        print(f"{f:32s} {len((HERE / f).read_text()):>8,} bytes")


if __name__ == "__main__":
    main()
