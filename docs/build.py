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
R_MC_SRC = (CODE / "mc_size_check.R").read_text()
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
    def lk(href, label, key, short=None):
        cur = ' aria-current="page"' if key == here else ""
        if short is None:
            return f'<a href="{href}"{cur}>{label}</a>'
        # a shorter label on phones, so the nav stays on one line
        return (f'<a href="{href}"{cur} aria-label="{label}">'
                f'<span class="lbl-long" aria-hidden="true">{label}</span>'
                f'<span class="lbl-short" aria-hidden="true">{short}</span></a>')
    return f"""<header class="lab">
  <div class="wrap bar">
    <span class="wordmark"><a href="https://www.sgarciatorres.com/">Sebastian Garcia-Torres</a><span class="sep">/</span><a class="here" href="overview.html">Methods Lab</a></span>
    <nav aria-label="Methods Lab">
      <a class="home-link" href="https://www.sgarciatorres.com/">&larr; Home</a>
      {lk('overview.html', 'Overview', 'home')}
      {lk('ensemble-hte.html', 'Ensemble HTE', 'hte', 'HTE')}
      {lk('imbalanced-prediction.html', 'Imbalanced prediction', 'imb', 'Imbalanced')}
    </nav>
    {TOGGLE}
  </div>
</header>"""


FOOTER = """<footer class="lab">
  <div class="wrap bar">
    <span>Sebastian Garcia-Torres &middot; Harvard CID</span>
  </div>
</footer>"""


# Versioned by content, so a browser holding an older copy (GitHub Pages
# lets browsers reuse files for ten minutes) fetches the new one at once
# instead of pairing new pages with old styles.
def _ver(name):
    import hashlib
    return hashlib.md5((HERE / name).read_bytes()).hexdigest()[:8]


LAB_JS = f'<script src="lab.js?v={_ver("lab.js")}"></script>'
CSS_VER = _ver("lab.css")


def page(title: str, here: str, body: str, data_blocks: str = LAB_JS, standalone=True) -> str:
    head = f"""<title>{title}</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
{FONTS}
<link rel="stylesheet" href="lab.css?v={CSS_VER}">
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
    a = IMB["arms"]
    m = IMB["meta"]
    _sh = {r["estimator"]: r for r in IMB["share_seeds"]}
    sh_r, sh_c = _sh["respondents only"], _sh["sum of probabilities, recalibrated"]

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
          linear predictor, sorted group effects and classification analysis, estimated fold by
          fold, pooled by median over {HTE['config']['M'] * HTE['config']['K']} sample splits, and
          accompanied by a simulation check of the pooled test's size.</p>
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
        <p class="sub" style="font-size:0.95rem">On the simulated survey,
          {num(100 * IMB['prevalence'], 1)}% of respondents report carrying a weapon, against
          {num(100 * m['true_rate_nonresp'], 1)}% of the students who skipped the question. Filling
          in the gaps with recalibrated probabilities reduces the error in the overall share from
          {num(abs(sh_r['bias_pp']), 2)} to {num(abs(sh_c['bias_pp']), 2)} percentage points,
          averaged over {len(IMB['seeds'])} simulated surveys.</p>
        <p class="go"><a href="imbalanced-prediction.html">Open</a></p>
      </article>
    </div>
  </div>

  <section class="band"><div class="wrap">
    <h2>How to use these pages</h2>
    <div class="narrow">
      <p>The goal box at the top of each page states what the method is for, which should be
        enough to decide whether it fits a given problem. The code is folded so that the text
        leads, and opens in place. Every number in the text, in the tables and in the figures is
        read from the results files the scripts write, so the pages cannot drift from the
        code.</p>
      <p>Each demo simulates its own data with a known answer. That is deliberate: real data
        cannot show whether an estimator recovered the truth, and an implementation that cannot
        recover a planted truth should not be pointed at data where nobody knows it.</p>
    </div>

    <div class="runbox">
      <h3>Run them</h3>
      <pre># from the repository root
Rscript code/ensemble_hte_demo.R            # ~{round(HTE['runtime_sec'] / 60)} min on 4 cores
python  code/imbalanced_prediction_demo.py  # ~{round(IMB['runtime_sec'] / 60)} min
Rscript code/mc_size_check.R                # size and power of the pooled test, ~30 min</pre>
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

    <text x="0" y="86" font-size="10.5" opacity="0.65">(a) ONE INNER SPLIT OF THE COMPLEMENT, ALSO BY HOUSEHOLD</text>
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

    mc_path = RESULTS / "hte_size_check.json"
    assert mc_path.exists(), "run code/mc_size_check.R first: results/hte_size_check.json is missing"
    MC = json.loads(mc_path.read_text())
    mz, mp = MC["size"], MC["power"]

    words = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
             7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    W = lambda n: words.get(n, str(n))
    ordinal = lambda k: {1: "first", 2: "second", 3: "third", 4: "fourth",
                         5: "fifth", 6: "sixth", 7: "seventh"}.get(k, str(k) + "th")

    def cnt(rate, n):
        """'7 of 150 (4.7%)' -- a rejection rate as a count, never a bare percent."""
        k = round(rate * n)
        return f"{k} of {n} ({num(100 * rate, 1)}%)"

    gates_rows = [{"label": f"G{i + 1}", "est": r["est"], "se": r["se"], "p": r["p"],
                   "truth": truth_g[i]} for i, r in enumerate(g)]
    gates_rows.append({"label": "G4 − G1", "est": tb["est"], "se": tb["se"], "p": tb["p"],
                       "truth": truth_g[3] - truth_g[0]})
    cover = sum(1 for r in gates_rows[:-1] if abs(r["est"] - r["truth"]) <= 1.96 * r["se"])

    # the placebos, read from the results rather than asserted
    plac = [r for r in clan if r["variable"] not in drivers]
    plac_sig = [r for r in plac if r["p"] < 0.05]
    plac_null = [r for r in plac if r["p"] >= 0.05]
    if len(plac_sig) == 0:
        placebo_txt = ("neither comes close to significance ("
                       + " and ".join(f"p&nbsp;=&nbsp;{num(r['p'], 2)}" for r in plac) + ")")
    elif len(plac_sig) == 1:
        placebo_txt = (f"{plac_null[0]['variable']} shows nothing "
                       f"(p&nbsp;=&nbsp;{num(plac_null[0]['p'], 2)}), while "
                       f"{plac_sig[0]['variable']} crosses the 5 percent threshold "
                       f"(p&nbsp;=&nbsp;{num(plac_sig[0]['p'], 4)})")
    else:
        placebo_txt = ("both cross the 5 percent threshold ("
                       + " and ".join(f"p&nbsp;=&nbsp;{num(r['p'], 4)}" for r in plac) + ")")

    # how close the pooled beta2 is to what it is estimating
    b2 = b["beta2_het"]
    gap2 = abs(b2["est"] - b2["target"])
    if gap2 <= b2["se"]:
        b2_fit = "within one standard error of its target"
    else:
        b2_fit = "within two standard errors of its target"

    n_insig = sum(1 for p in per["beta2_p"] if p >= 0.05)
    per_lo, per_hi = min(per["beta2"]), max(per["beta2"])

    # Prose claims that cannot be phrased as counts: checked here, so the
    # build stops rather than publish a sentence the numbers contradict.
    claims = {
        "GATES rises monotonically": all(g[i + 1]["est"] >= g[i]["est"]
                                         for i in range(len(g) - 1)),
        "extreme GATES groups separate from zero": g[0]["p"] < 0.05 and g[-1]["p"] < 0.05,
        "heterogeneity detected": b2["p"] < 1e-3,
        "average effect recovered as a null": b["beta1_ate"]["p"] > 0.10,
        "pooled SE wider than the naive SE": b2["se"] > b2["se_naive"],
        "beta2 within 2 SE of its target": gap2 <= 1.96 * b2["se"],
        "beta1 target equals the true ATE": abs(b["beta1_ate"]["target"] - tr["ate"]) < 0.05,
        "at least one placebo is quiet": any(r["p"] >= 0.10 for r in plac),
        "size at most 10% at nominal 5%": mz["beta2_at_05"] <= 0.10 and mz["gap_at_05"] <= 0.10,
        "power exceeds size": mp["beta2_at_05"] > mz["beta2_at_05"],
    }
    failed = [k for k, ok in claims.items() if not ok]
    assert not failed, f"HTE page text contradicts the results: {failed}"

    conserv_txt = ("below the nominal level, which is the conservatism the doubled "
                   "median p-value was expected to show"
                   if max(mz["beta2_at_05"], mz["gap_at_05"]) < 0.05 else
                   "close to the nominal level")
    insig_txt = (f"In {W(n_insig)} of the {cfg['M']} runs the heterogeneity would not have "
                 f"been significant at 5 percent." if n_insig > 0 else
                 f"Every run finds the heterogeneity, but the estimate it reports ranges "
                 f"from {num(per_lo, 2)} to {num(per_hi, 2)}, a spread the reported "
                 f"standard error has to own.")

    clan_tbl = "".join(
        f"""<tr><td class="name">{r['variable']}{'' if r['variable'] in drivers else ' <span class="sub">placebo</span>'}</td>
<td>{num(r['bottom'], 2)}</td><td>{num(r['top'], 2)}</td>
<td class="pos">{num(r['est'], 3)}<span class="star">{stars(r['p'])}</span></td>
<td>{num(r['se'], 3)}</td><td>{'&lt;0.0001' if r['p'] < 1e-4 else num(r['p'], 4)}</td></tr>"""
        for r in clan)

    blp_tbl = "".join(
        f"""<tr><td class="name">{lbl}</td><td class="pos">{num(r['est'], 3)}<span class="star">{stars(r['p'])}</span></td>
<td>{num(r['se'], 3)}</td><td>{num(r['se_naive'], 3)}</td>
<td>{'&lt;0.0001' if r['p'] < 1e-4 else num(r['p'], 4)}</td><td>{num(r['target'], 3)}</td></tr>"""
        for lbl, r in (
            ("&beta;<sub>1</sub> (average effect)", b["beta1_ate"]),
            ("&beta;<sub>2</sub> (heterogeneity loading)", b["beta2_het"])))

    solo_tbl = "".join(
        f"""<tr{' class="rule"' if r['algorithm'] == 'ensemble' else ''}>
<td class="name">{'<b>ensemble of the winners</b>' if r['algorithm'] == 'ensemble' else r['algorithm']}</td>
<td class="pos">{num(r['holdout_rloss'], 4)}</td><td>{num(r['rank_cor'], 3)}</td>
<td>{num(r['rmse_cate'], 3)}</td>
<td>{'' if r['selection_rate'] is None else num(r['selection_rate'], 2)}</td></tr>"""
        for r in solo)

    ens = next(r for r in solo if r["algorithm"] == "ensemble")
    by_loss = sorted(solo, key=lambda r: r["holdout_rloss"])
    by_rank = sorted(solo, key=lambda r: -r["rank_cor"])
    by_rmse = sorted(solo, key=lambda r: r["rmse_cate"])
    ens_loss_rk = by_loss.index(ens) + 1
    ens_corr_rk = by_rank.index(ens) + 1
    ens_rmse_rk = by_rmse.index(ens) + 1
    best_loss = by_loss[0] if by_loss[0] is not ens else by_loss[1]
    best_corr = by_rank[0] if by_rank[0] is not ens else by_rank[1]
    best_loss_corr_rk = by_rank.index(best_loss) + 1
    best_corr_loss_rk = by_loss.index(best_corr) + 1

    mc_rows = f"""<tr><td class="name">BLP heterogeneity (&beta;<sub>2</sub>)</td>
<td class="pos">{cnt(mz['beta2_at_05'], mz['n'])}</td>
<td>{cnt(mz['beta2_at_10'], mz['n'])}</td>
<td>{cnt(mp['beta2_at_05'], mp['n'])}</td></tr>
<tr><td class="name">GATES, top minus bottom quartile</td>
<td class="pos">{cnt(mz['gap_at_05'], mz['n'])}</td>
<td>{cnt(mz['gap_at_10'], mz['n'])}</td>
<td>{cnt(mp['gap_at_05'], mp['n'])}</td></tr>
<tr class="rule"><td class="name">&beta;<sub>2</sub> from a single repetition</td>
<td>{cnt(mz['single_at_05'], mz['n'])}</td>
<td></td>
<td>{cnt(mp['single_at_05'], mp['n'])}</td></tr>"""

    hte_refs = refs([
        ("Chernozhukov, V., Demirer, M., Duflo, E. &amp; Fern&aacute;ndez-Val, I. "
         "<em>Generic Machine Learning Inference on Heterogeneous Treatment Effects in "
         "Randomized Experiments</em>. arXiv:1712.04802; NBER Working Paper 24678.",
         "https://arxiv.org/abs/1712.04802",
         "The estimands on this page (BLP, GATES and CLAN) and the median aggregation over "
         "splits with doubled p-values that this script uses."),
        ("Fava, B. (2025). <em>Training and Testing with Multiple Splits: A Central Limit "
         "Theorem for Split-Sample Estimators</em>. arXiv:2511.04957.",
         "https://arxiv.org/abs/2511.04957",
         "A central limit theorem for split-sample averages: the exact and less conservative "
         "alternative to the median pooling used here."),
        ("Nie, X. &amp; Wager, S. (2021). Quasi-oracle estimation of heterogeneous treatment "
         "effects. <em>Biometrika</em> 108(2), 299&ndash;319.",
         "https://doi.org/10.1093/biomet/asaa076",
         "The R-learner loss that lets six different learners be ranked on one scale."),
        ("<code class=\"inline\">GenericML</code> (R package)",
         "https://cran.r-project.org/package=GenericML",
         "Reference implementation of the Chernozhukov et&nbsp;al. estimator."),
        ("<code class=\"inline\">ensembleHTE</code> (R package)",
         "https://github.com/bfava/ensembleHTE",
         "Implements the averaged many-splits estimator of Fava (2025). The implementation to "
         "use in production work."),
    ])

    body = f"""
  <div class="wrap" style="padding-block: clamp(2.2rem, 5vh, 3.4rem)">
    <p class="eyebrow">Method 01 &middot; R</p>
    <h1>Heterogeneous treatment effects</h1>
    {goalbox([
        ("Question", "In a randomised trial, is the effect the same for everyone, and if not, who gains and who loses?"),
        ("Input", "Outcome, treatment, covariates, and the assignment probabilities. Clustered and stratified designs are handled."),
        ("Output", "Three summaries, each with a standard error and a p-value: how much heterogeneity there is (BLP), the effect in each quartile of predicted benefit (GATES), and which covariates describe the most- and least-affected groups (CLAN)."),
        ("Use it when", "The effect of an experiment may vary across people, and the finding has to hold up when a referee asks what another random split would have shown."),
    ])}
    <div class="narrow" style="margin-top:2rem">
      <p>Randomised trials are usually summarised by one number, the average effect. Averages
        hide structure: a program can help some participants, leave most unchanged and harm
        others, and whether it should be scaled, targeted or redesigned depends on that
        structure. The difficulty is that individual effects have to be estimated with flexible
        methods, and a hypothesis suggested by a fitted model cannot be tested on the data that
        produced it.</p>
      <p>Chernozhukov, Demirer, Duflo and Fern&aacute;ndez-Val resolve this by changing the
        target of inference. Instead of the individual effect function, they test three summaries
        of it, each estimated on data the learner never saw: the best linear predictor of the
        effect (BLP), the average effect by group of predicted benefit (GATES), and the covariate
        profile of the most and least affected (CLAN). A single sample split is
        arbitrary, and the answer moves with the seed, so the procedure is repeated over many
        splits and the medians are reported, with p-values doubled to pay for taking the median.
        This is valid and deliberately conservative. Fava (2025) proves a central limit theorem
        for split-sample averages, which gives an exact and less conservative way to pool the
        splits; his <code class="inline">ensembleHTE</code> package implements it.</p>
      <p>This page implements the median-pooled procedure step by step in plain R and runs it on
        a simulated trial in which every individual effect is known, so each estimate appears
        next to the value it is estimating. Two parts go beyond a demonstration.
        Section&nbsp;2 shows how far the answer moves across splits, which is the problem the
        pooling exists to solve, and Section&nbsp;6 reruns the entire procedure on
        {mz['n']} trials with no heterogeneity at all, to measure how often the pooled test
        rejects a true null. The implementation is a simplified version of a pipeline I built and
        use as a research assistant in the analysis of a randomised controlled trial; the run box
        lists the simplifications.</p>
      <p>The rest of the page is organised as follows. Section&nbsp;1 states what is estimated
        and where this implementation differs from the original procedure. Sections 2 and 3
        present the splitting problem and the estimation pipeline. Sections 4 and 5 describe the
        simulated trial and the results, Section&nbsp;6 the size and power of the pooled tests,
        and Section&nbsp;7 whether the ensemble of learners earns its place.</p>
    </div>
  </div>

  <section class="band"><div class="wrap">
    <h2><span class="num">01</span>The method</h2>
    <div class="narrow">
      <p>The three estimands answer the questions applied work asks. The BLP regression measures
        whether the predicted effects line up with the true ones at all: its second coefficient
        is zero when the prediction is pure noise and grows with genuine heterogeneity. GATES
        sorts people into quartiles of predicted benefit and estimates the effect in each, which
        gives the shape of the heterogeneity. CLAN describes who sits in the extreme quartiles.
        All three are estimated on held-out data only.</p>
      <p>Table&nbsp;1 lists what this implementation keeps from Chernozhukov et&nbsp;al. and
        where it differs. The differences are in the plumbing rather than the estimands:
        cross-fitting instead of one auxiliary and one main sample, so that every observation is
        held out once per repetition, and a tournament that chooses the learner inside each fold
        instead of a single learner chosen in advance.</p>
    </div>
    <div class="tablewrap">
      <table class="data cmp">
        <caption>Table 1: The original procedure and this implementation</caption>
        <thead><tr><th></th><th>Chernozhukov et&nbsp;al.</th><th>This implementation</th></tr></thead>
        <tbody>
          <tr><td class="name">Estimands</td><td class="name">BLP, GATES, CLAN</td><td class="name">the same, unchanged</td></tr>
          <tr><td class="name">Splitting</td><td class="name">auxiliary / main, repeated S times</td><td class="name">M&nbsp;&times;&nbsp;K cross-fitting; every observation is held out once per repetition</td></tr>
          <tr><td class="name">Proxy</td><td class="name">one ML method, chosen by the analyst</td><td class="name">six candidates, ranked by R-loss inside each fold's training data</td></tr>
          <tr><td class="name">Point estimate</td><td class="name">median over splits</td><td class="name">median over all {nsplit} fold-level estimates</td></tr>
          <tr><td class="name">Standard error</td><td class="name">split-specific bounds, median-aggregated</td><td class="name">&radic;median(se&sup2;&nbsp;+&nbsp;(est&nbsp;&minus;&nbsp;median)&sup2;)</td></tr>
          <tr><td class="name">p-value</td><td class="name">2&nbsp;&times;&nbsp;median of split p-values</td><td class="name">min(1,&nbsp;2&nbsp;&times;&nbsp;min(median&nbsp;p&#8314;,&nbsp;median&nbsp;p&#8315;))</td></tr>
          <tr><td class="name">Justification</td><td class="name">conservative by construction</td><td class="name">the same; Section&nbsp;6 measures the conservatism</td></tr>
        </tbody>
      </table>
    </div>
    <div class="narrow">
      <p class="sub">The published Chernozhukov et&nbsp;al. estimator is implemented in
        <a href="https://cran.r-project.org/package=GenericML" target="_blank" rel="noopener">GenericML</a>;
        the averaged many-splits estimator of Fava (2025) in
        <a href="https://github.com/bfava/ensembleHTE" target="_blank" rel="noopener">ensembleHTE</a>.
        The script here spells the steps out in plain R instead of calling either, so that each
        one can be read and changed.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">02</span>Why one split is not enough</h2>
    <div class="narrow">
      <p>The demo runs the whole procedure {cfg['M']} times on the same data, changing only the
        random split. Each run is what a single analysis would have reported. The heterogeneity
        coefficient ranges from {num(per_lo, 2)} to {num(per_hi, 2)} across those runs.
        {insig_txt}</p>
    </div>
    <figure class="wide">
      <div class="plot" id="fig-strip"></div>
      <figcaption><b>Figure 1:</b> Each tick is one complete run of the procedure: one seed, one
        answer. The pooled estimate is {num(b['beta2_het']['est'], 2)}. Averaging the runs' own
        standard errors gives {num(b['beta2_het']['se_naive'], 3)} and ignores the fact that the
        runs disagree; adding the spread across runs gives {num(b['beta2_het']['se'], 3)},
        {round(100 * (b['beta2_het']['se'] / b['beta2_het']['se_naive'] - 1))} percent wider. The
        wider interval is the honest one.</figcaption>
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
      <figcaption><b>Figure 2:</b> One fold of one repetition. The inner split exists so the
        candidates can be ranked on data none of them was fitted on. The winners are then
        refitted on the whole training complement, because ranking was the only thing the score
        part was needed for.</figcaption>
    </figure>
    <div class="narrow">
      <p>Ranking six different learners on the same scale requires writing the effect function as
        a weighted least-squares problem. With m(x)&nbsp;=&nbsp;E[Y|X] and the known assignment
        probability e(x), the R-learner identity
        Y&nbsp;&minus;&nbsp;m(x)&nbsp;=&nbsp;(D&nbsp;&minus;&nbsp;e(x))&nbsp;&tau;(x)&nbsp;+&nbsp;error
        turns any regression learner into a candidate estimator of &tau;, and gives all of them a
        common loss (Nie &amp; Wager, 2021).</p>
    </div>
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, '# R-loss on data the candidate never saw', 'process_repetition <- function').rstrip(), 'the loss that ranks the candidates')}
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, '# --- (a) nuisance', '  list(ite = ite, ite_algo').rstrip(), 'one fold, start to finish')}
    <div class="narrow">
      <p>Inference is one weighted regression per repetition and fold, on that fold's rows only,
        with Horvitz&ndash;Thompson weights 1/[p(1&minus;p)] and standard errors clustered at the
        household. The proxy is demeaned and cut into quartiles within the fold; a full-sample
        mean or full-sample quantiles would let the other folds back in.</p>
    </div>
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, 'HT_w <- function', 'gates_fold <- function').rstrip(), 'the best linear predictor, one fold at a time')}
    {codeblock('r', 'code/ensemble_hte_demo.R', slice_src(R_SRC, 'pool_splits <- function', '# ------').rstrip(), 'pooling across splits')}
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
        opposite sign, so that no single learner family is right for all of it. The average
        effect is {num(tr['ate'], 3)} and {round(100 * tr['share_negative'])} percent of people
        are genuinely harmed. A trial report that stops at the average calls this a null
        result.</p>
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
        demeaned proxy: zero when the proxy is noise, one when the proxy equals the true effect.
        When the proxy is a compressed version of the truth, which is the usual case, the slope
        of the true effect on the proxy exceeds one, so a &beta;<sub>2</sub> above one is
        expected. Because the simulation knows every true effect, the value each coefficient is
        estimating can be computed exactly; Table&nbsp;2 reports it in the target column.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 2: Best linear predictor of the treatment effect</caption>
        <thead><tr><th>term</th><th>estimate</th><th>SE</th><th>SE if splits ignored</th><th>p</th><th>target</th></tr></thead>
        <tbody>{blp_tbl}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Medians over {nsplit} fold-level estimates, with the
      standard error inflated by the across-split spread and the doubled median p-value.
      &ldquo;SE if splits ignored&rdquo; averages the fold-level standard errors instead. The
      target column is computed from the true effects of the simulation: the mean effect for
      &beta;<sub>1</sub>, and the slope of the true effect on the demeaned proxy for
      &beta;<sub>2</sub>, aggregated across folds by median.</p>
    <div class="narrow">
      <p>The average effect is recovered as a null ({num(b['beta1_ate']['est'], 3)} against a
        true {num(tr['ate'], 3)}, p&nbsp;=&nbsp;{num(b['beta1_ate']['p'], 2)}), and the
        heterogeneity is found: {num(b2['est'], 2)} against a target of {num(b2['target'], 2)},
        {b2_fit}, with p&nbsp;{'&lt; 0.0001' if b2['p'] < 1e-4 else '= ' + num(b2['p'], 4)}.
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
      <figcaption><b>Figure 3:</b> Sorted group average treatment effects. The rise from G1 to G4
        is monotone, both extreme groups separate from zero, and {W(cover)} of the four estimates
        contain the true group effect in their 95 percent interval. The gap between the extreme
        quartiles is {num(tb['est'], 2)} against a true
        {num(truth_g[3] - truth_g[0], 2)}.</figcaption>
    </figure>

    <div class="narrow">
      <p>CLAN compares covariate means between the most- and the least-affected quartile. x1, x2
        and x4 are the three covariates the true effect depends on; x7 and x9 play no part in it
        and are included as placebos.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 3: Classification analysis, most- minus least-affected quartile</caption>
        <thead><tr><th>covariate</th><th>G1 mean</th><th>G4 mean</th><th>difference</th><th>SE</th><th>p</th></tr></thead>
        <tbody>{clan_tbl}</tbody>
      </table>
    </div>
    <div class="narrow">
      <p>The three drivers separate sharply. Of the two placebos, {placebo_txt}. The CLAN
        p-values are computed covariate by covariate, with no adjustment for the number of
        comparisons, so among several placebos an occasional p-value below 0.05 is to be
        expected; in applied work, the covariates to examine should be specified before
        estimation.</p>
    </div>
    <figure>
      <div class="plot" id="fig-proxy"></div>
      <figcaption><b>Figure 4:</b> The estimated proxy against the true effect, for 700 randomly
        chosen people. Rank correlation {num(HTE['rank_cor'], 3)}: good enough to sort people,
        visibly not a point estimate of any individual's effect. The compression towards the
        middle is why the target for &beta;<sub>2</sub> exceeds one.</figcaption>
    </figure>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">06</span>Does the test reject at the right rate?</h2>
    <div class="narrow">
      <p>A simulated trial in which the heterogeneity is found shows that the procedure can
        detect an effect that is there. It does not show that the p-values mean what they claim.
        That requires the opposite experiment: simulate many trials in which the treatment effect
        is the same constant for everyone, run the entire procedure, from the tournament to the
        pooling, on each of them, and count how often the tests reject. A test with
        a nominal size of 5 percent may reject in at most about 5 percent of such trials; because
        the doubled median p-value is conservative by construction, the rejection rate should
        come out below that. Table&nbsp;4 counts the rejections, and repeats the exercise on
        trials with the heterogeneous effect of Section&nbsp;4 to measure power.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 4: Rejection rates over independently simulated trials</caption>
        <thead><tr><th>test</th><th>no heterogeneity, nominal 5%</th><th>no heterogeneity, nominal 10%</th><th>with heterogeneity, nominal 5%</th></tr></thead>
        <tbody>{mc_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> {mz['n']} trials without and {mp['n']} trials with
      heterogeneity, each independently simulated and analysed with the full procedure. To keep
      the runtime at about half an hour, these trials are smaller than the one on this page:
      {MC['config']['n_clusters'] * MC['config']['cluster_size']:,} people in
      {MC['config']['n_clusters']} households and M&nbsp;=&nbsp;{MC['config']['M']} repetitions
      of K&nbsp;=&nbsp;{MC['config']['K']} folds, with the learners, the tournament and the
      pooling unchanged. The last row is the test a single repetition of the procedure would have
      delivered.</p>
    <div class="narrow">
      <p>Under the null, the pooled &beta;<sub>2</sub> test rejects in
        {cnt(mz['beta2_at_05'], mz['n'])} trials at a nominal 5 percent and the GATES comparison
        in {cnt(mz['gap_at_05'], mz['n'])}: {conserv_txt}. The median pooled estimate is
        {num(mz['med_est'], 2)} under the null and {num(mp['med_est'], 2)} with heterogeneity,
        where the same tests reject in {cnt(mp['beta2_at_05'], mp['n'])} and
        {cnt(mp['gap_at_05'], mp['n'])} of the trials. A conservative test gives up power
        somewhere; at this effect size, none of that is visible, and pooling over splits even
        beats the single repetition, which misses the effect in
        {cnt(1 - mp['single_at_05'], mp['n'])} trials.</p>
    </div>
    {codeblock('r', 'code/mc_size_check.R', slice_src(R_MC_SRC, '# One complete run of the procedure', 'run_block <- function').rstrip(), 'one trial of the size check')}
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">07</span>Does the ensemble earn its place?</h2>
    <div class="narrow">
      <p>The demo refits every candidate on each fold, not only the winners, so each learner's
        own cross-fitted proxy can be compared with the ensemble's. The comparison is on held-out
        R-loss, the quantity the tournament minimises, with the rank correlation and the RMSE
        against the true effect alongside.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 5: Each learner alone, against the ensemble of the tournament winners</caption>
        <thead><tr><th>learner</th><th>held-out R-loss</th><th>rank corr. with truth</th><th>RMSE vs truth</th><th>selection rate</th></tr></thead>
        <tbody>{solo_tbl}</tbody>
      </table>
    </div>
    <div class="narrow">
      <p>No single learner is best at everything. <b>{best_loss['algorithm']}</b> has the lowest
        R-loss but comes {ordinal(best_loss_corr_rk)} of {len(solo)} on rank correlation
        ({num(best_loss['rank_cor'], 3)}); <b>{best_corr['algorithm']}</b> ranks people best
        ({num(best_corr['rank_cor'], 3)}) but comes {ordinal(best_corr_loss_rk)} on R-loss. The
        ensemble comes {ordinal(ens_loss_rk)} on R-loss, within
        {num(abs(ens['holdout_rloss'] - best_loss['holdout_rloss']), 5)} of the best,
        {ordinal(ens_corr_rk)} on rank correlation and {ordinal(ens_rmse_rk)} on RMSE. It wins
        nothing outright. What it delivers is a position near the top on every metric without the
        winning learner having to be known in advance, which is the case for running a tournament
        rather than picking a favourite.</p>
      <p>The selection rates show that the tournament does not settle on one answer: they are
        spread across the pool and change from fold to fold.</p>
    </div>
    <figure>
      <div class="plot" id="fig-tournament"></div>
      <figcaption><b>Figure 5:</b> Share of the {cfg['M'] * cfg['K']} fold-level tournaments in
        which each learner finished in the top {cfg['tournament_k']}, with its median R-loss on
        the right. No learner wins every time.</figcaption>
    </figure>

    <h3 style="margin-top:3.4rem">References</h3>
    {hte_refs}

    <div class="runbox">
      <h3>Run it</h3>
      <pre>Rscript code/ensemble_hte_demo.R
Rscript code/mc_size_check.R</pre>
      <p class="sub" style="font-size:0.95rem">The demo takes {round(HTE['runtime_sec'])}&thinsp;s
        on {cfg['n_cores']} cores at M&nbsp;=&nbsp;{cfg['M']} and n&nbsp;=&nbsp;{n_obs:,}; a
        lower <code class="inline">M</code> gives a faster pass. The size check takes about half
        an hour on 8 cores. In the research pipeline this demo is based on, twelve tuned
        candidates compete rather than six, the baseline nuisance is refitted per candidate
        rather than shared, and only the winners are refitted; this script refits every candidate
        so that Section&nbsp;7 can exist. All numbers on this page are read from the results
        files the two scripts write.</p>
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
    m = IMB["meta"]
    cfg = IMB["config"]
    sel = IMB["selected"]
    val = IMB["validation"]
    cal = IMB["calibration"]
    nr = IMB["nonresp"]
    cl = IMB["cells"]
    seeds = IMB["seeds"]
    S = len(seeds)

    words = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
             7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    W = lambda n: words.get(n, str(n))

    def surveys(n):
        """'in all five surveys' / 'in three of five surveys' -- counted, never asserted."""
        return f"in all {W(S)} surveys" if n == S else f"in {W(n)} of {W(S)} surveys"

    def rng(r, k, d=3, pct=False):
        f = (lambda v: num(100 * v, d)) if pct else (lambda v: num(v, d))
        return (f"{f(r[k])}<span class=\"rng\">[{f(r[k + '_min'])}, "
                f"{f(r[k + '_max'])}]</span>")

    # ---- Part 2: the four treatments, by survey
    ex = {r["arm"]: r for r in IMB["experiment_arms"]}
    nothing, weighting = ex["nothing"], ex["class weighting"]
    smote_03, smote_bal = ex["SMOTE, ratio 0.3"], ex["SMOTE, balanced"]
    arm_seed = {(r["arm"], r["seed"]): r for r in IMB["experiment_arms_by_seed"]}

    def count(f):
        return sum(1 for s in seeds if f(s))

    n_smote_bal_worse = count(lambda s: arm_seed[("SMOTE, balanced", s)]["pr_auc"]
                              < arm_seed[("nothing", s)]["pr_auc"])
    n_smote_03_worse = count(lambda s: arm_seed[("SMOTE, ratio 0.3", s)]["pr_auc"]
                             < arm_seed[("nothing", s)]["pr_auc"])
    n_recall_up = count(lambda s: arm_seed[("SMOTE, balanced", s)]["recall_half"]
                        > arm_seed[("nothing", s)]["recall_half"])
    n_weight_worse = count(lambda s: arm_seed[("class weighting", s)]["pr_auc"]
                           < arm_seed[("nothing", s)]["pr_auc"])
    best_rank = max(ex.values(), key=lambda r: r["pr_auc"])

    # ---- Part 2: rarity, by survey
    sweep = IMB["rarity_sweep"]
    s_hi, s_lo = sweep[0], sweep[-1]
    sw_seed = IMB["rarity_sweep_by_seed"]
    n_ratio_below = {lv["level"]: sum(1 for r in sw_seed if r["level"] == lv["level"]
                                      and r["ratio"] < 1) for lv in sweep}

    # ---- Part 2: the shares, by survey
    R, CCR, CCX = ("respondents only", "classify and count, refitted model",
                   "classify and count, cross-fitted")
    RAW, CAL, ORA = ("sum of probabilities, uncorrected", "sum of probabilities, recalibrated",
                     "sum of true probabilities (benchmark)")
    sh = {r["estimator"]: r for r in IMB["share_seeds"]}
    sh_seed = {(r["estimator"], r["seed"]): r for r in IMB["share_seeds_by_seed"]}
    n_cal_beats_ccx = count(lambda s: sh_seed[(CAL, s)]["rmse_pp"] < sh_seed[(CCX, s)]["rmse_pp"])
    n_cal_beats_resp = count(lambda s: sh_seed[(CAL, s)]["rmse_pp"] < sh_seed[(R, s)]["rmse_pp"])
    n_resp_low = count(lambda s: sh_seed[(R, s)]["bias_pp"] < 0)
    feasible = [R, CCR, CCX, RAW, CAL]

    # Prose claims that cannot be phrased as counts. If the results change
    # and one of these stops holding, the build stops instead of publishing
    # a sentence that the numbers contradict.
    feas_rmse = {k: sh[k]["rmse_pp"] for k in feasible}
    claims = {
        "SMOTE balanced lowers mean PR-AUC": smote_bal["pr_auc"] < nothing["pr_auc"],
        "SMOTE balanced raises mean recall": smote_bal["recall_half"] > nothing["recall_half"],
        "weighting raises recall": weighting["recall_half"] > nothing["recall_half"],
        "PR-AUC falls with rarity": s_lo["weighted"] < s_hi["weighted"],
        "respondents-only share is too low": sh[R]["bias_pp"] < 0,
        "recalibrated sum is the most accurate feasible": min(feas_rmse, key=feas_rmse.get) == CAL,
        "recalibrated sum leaves the coefficient near 1": abs(sh[CAL]["slope"] - 1) < 0.1,
        "respondents-only and label counts attenuate it": max(sh[R]["slope"], sh[CCX]["slope"]) < 0.9,
        "rebalancing raises the mean probability": smote_bal["mean_prob"] > nothing["mean_prob"]
                                                   and weighting["mean_prob"] > nothing["mean_prob"],
        "the untreated model's probabilities are too low": nothing["mean_prob"] < 0.9 * nothing["observed"],
        "filling in leaves non-respondents understated": nr["sum_probs"] < nr["true"],
        "refitted threshold is worse than cross-fitted": abs(sh[CCR]["bias_pp"]) > abs(sh[CCX]["bias_pp"]),
        "recalibration moves the mean to the observed share": abs(cal["recalibrated"] - cal["observed"]) < 2e-3,
    }
    failed = [k for k, ok in claims.items() if not ok]
    assert not failed, f"page text contradicts the results: {failed}"
    w_less = (" but by less than with oversampling"
              if weighting["pr_auc"] > max(smote_03["pr_auc"], smote_bal["pr_auc"]) else "")

    # worst-case bounds on the overall share, if nothing is assumed about the
    # students who skipped the question (Manski, 1989)
    lo_bound = m["n_positives_answered"] / m["n"]
    hi_bound = (m["n_positives_answered"] + m["n"] - m["n_answered"]) / m["n"]

    imb_refs = refs([
        ("Ash, E., Galletta, S. &amp; Giommoni, T. (2025). A machine learning approach to "
         "analyze and support anticorruption policy. <em>American Economic Journal: "
         "Economic Policy</em> 17(2), 162&ndash;93.",
         "https://doi.org/10.1257/pol.20210618",
         "Predicts corruption in local governments with gradient-boosted trees. Their ROC-AUC of "
         "0.78 is a useful benchmark for applied prediction in economics."),
        ("Battaglia, L., Christensen, T., Hansen, S. &amp; Sacher, S. (2024). <em>Inference for "
         "Regression with Variables Generated by AI or Machine Learning.</em> arXiv:2402.15585.",
         "https://arxiv.org/abs/2402.15585",
         "Shows that regressions on variables generated by machine learning, including imputed "
         "labels, are biased and that standard inference is invalid, and derives corrections. "
         "Discussed in Section 5."),
        ("Bella, A., Ferri, C., Hern&aacute;ndez-Orallo, J. &amp; Ram&iacute;rez-Quintana, M.&nbsp;J. "
         "(2010). Quantification via probability estimators. <em>Proceedings of the IEEE "
         "International Conference on Data Mining</em>, 737&ndash;742.",
         "https://doi.org/10.1109/ICDM.2010.75",
         "Estimates a share by averaging predicted probabilities instead of counting labels."),
        ("Campedelli, G.&nbsp;M., Daniele, G. &amp; Le Moglie, M. (2024). "
         "<em>Mafia, Politics and Machine Predictions.</em> CEPR Discussion Paper 19322.",
         "https://cepr.org/publications/dp19322",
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
        ("Forman, G. (2008). Quantifying counts and costs via classification. <em>Data Mining "
         "and Knowledge Discovery</em> 17(2), 164&ndash;206.",
         "https://doi.org/10.1007/s10618-008-0097-y",
         "Names classify and count, and shows that it is biased when the share of positives in "
         "a group differs from the share at which the classifier was set."),
        ("Gonz&aacute;lez, P., Casta&ntilde;o, A., Chawla, N.&nbsp;V. &amp; del Coz, J.&nbsp;J. "
         "(2017). A review on quantification learning. <em>ACM Computing Surveys</em> 50(5), 74.",
         "https://doi.org/10.1145/3117807",
         "An introduction to the literature on estimating shares rather than classifying "
         "individuals."),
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
        ("Manski, C.&nbsp;F. (1989). Anatomy of the selection problem. <em>Journal of Human "
         "Resources</em> 24(3), 343&ndash;360.",
         "",
         "Bounds on a population quantity when some outcomes are missing and nothing is assumed "
         "about why. Discussed in Section 5."),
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
<td{' class="pos"' if r is best_rank else ''}>{rng(r, 'pr_auc')}</td>
<td>{rng(r, 'roc_auc')}</td>
<td class="pos">{rng(r, 'recall_half')}</td>
<td>{num(r['precision_half'], 3)}</td>
<td>{num(100 * r['flagged'], 2)}%</td>
<td>{rng(r, 'mean_prob', 3)}</td></tr>"""
        for r in IMB["experiment_arms"])

    sweep_rows = "".join(
        f"""<tr><td class="name">{num(100 * r['prevalence'], 1)}%</td>
<td>{round(r['n_positive']):,}</td>
<td class="pos">{rng(r, 'weighted')}</td>
<td>{rng(r, 'roc_auc')}</td>
<td>{rng(r, 'lift', 1)}</td>
<td>{rng(r, 'ratio', 2)}</td></tr>"""
        for r in sweep)

    share_label = {R: "respondents only", CCR: "classify and count, refitted model",
                   CCX: "classify and count, fold models", RAW: "sum of probabilities, not recalibrated",
                   CAL: "sum of probabilities, recalibrated", ORA: "sum of the true probabilities"}
    share_rows = "".join(
        f"""<tr{' class="rule"' if k == ORA else ''}>
<td class="name">{share_label[k]}{' <span class="sub">(unattainable)</span>' if k == ORA else ''}</td>
<td{' class="pos"' if k == CAL else ''}>{rng(sh[k], 'bias_pp', 2)}</td>
<td>{num(sh[k]['corr'], 3)}</td>
<td{' class="pos"' if k == CAL else ''}>{num(sh[k]['rmse_pp'], 2)}</td>
<td>{rng(sh[k], 'slope', 2)}</td></tr>"""
        for k in (R, CCR, CCX, RAW, CAL, ORA))

    body = f"""
  <div class="wrap" style="padding-block: clamp(2.2rem, 5vh, 3.4rem)">
    <p class="eyebrow">Method 02 &middot; Python &middot; a practitioner's guide</p>
    <h1>Predicting a rare outcome</h1>
    {goalbox([
        ("Question", "How to predict a rare and sensitive survey answer that many respondents skipped, so that the share of positive answers can be used in further analysis."),
        ("Input", "Respondents with their characteristics and an observed answer, and non-respondents with the same characteristics."),
        ("Output", "A share of positive answers for every school, grade and gender cell, built from the observed answers and the predicted probabilities of the non-respondents, together with what this share can and cannot be used for."),
        ("Use it when", "The predictions enter a second stage as a share or a rate, rather than being used to make decisions about individuals."),
    ])}
    <div class="narrow" style="margin-top:2rem">
      <p>Survey questions on sensitive behavior are often left unanswered, and the behavior they
        ask about is often rare. In applied work, the individual answers are frequently not the
        object of interest. What enters the analysis is a share, such as the proportion of
        students in a school cohort who report a behavior, used as a measure of peer exposure. If
        the students who skip the question differ from those who answer it, a share computed from
        respondents alone is biased, and the missing answers have to be predicted first.</p>
      <p>Three literatures address parts of this problem. The machine-learning literature on
        class imbalance studies how to classify individual cases, and often recommends rebalancing
        the training data with the Synthetic Minority Over-sampling Technique (SMOTE; Chawla et
        al., 2002). The evidence on whether this helps is mixed: applied work reports large gains
        in recall, for example Campedelli et al. (2024) when predicting mafia infiltration of city
        councils, while Elor and Averbuch-Elor (2022) find across many datasets that rebalancing
        does not improve strong classifiers such as gradient-boosted trees. The literature on
        quantification studies how to estimate the share of a class within a group rather than to
        classify individuals, and shows that labelling each case and counting the labels is biased
        when the share differs across groups (Forman, 2008; Gonz&aacute;lez et al., 2017). Finally,
        Battaglia et al. (2024) show that using variables generated by machine learning as
        regressors biases second-stage estimates and invalidates standard inference.</p>
      <p>On this page, I bring the three together in the pipeline I use for this problem, on
        simulated data in which the true answer of every student is known. Each experiment is
        repeated on {W(S)} independently simulated surveys, and I report the average and the range.
        Two results stand out. First, for gradient-boosted trees, oversampling does not improve how
        well the model ranks students by their risk. It raises the predicted probabilities, so that
        more students pass a fixed cutoff of 0.5, but the probabilities then no longer measure the
        chance of a yes answer. Second, when the goal is a share, the predicted probabilities should
        be recalibrated and summed rather than turned into yes or no labels and counted. Summed
        recalibrated probabilities give the most accurate cell shares of the methods I compare and,
        unlike the alternatives, leave the coefficient of a second-stage regression on the share
        approximately unbiased. They do not, however, fully remove the bias from non-response, and
        second-stage standard errors still have to account for the first stage.</p>
      <p>The problem is not hypothetical. In
        <a href="https://www.sgarciatorres.com/papers/risky-peers/" target="_blank" rel="noopener">Risky
        Peers and Crime</a> (with Olivier Marie and Max Steinhardt), the share of risk-prone peers
        in a school cohort has to be constructed from a risk-preference question that only part of
        the Add Health respondents answered, and that share is the regressor in a peer-effects
        design of the kind described above. The pipeline on this page is the simulated,
        self-contained version of the one I use there.</p>
      <p>The rest of this page is organized as follows. Section&nbsp;1 describes the simulated
        survey. Sections 2 to 5 present the four steps of the pipeline: imputing missing features,
        handling the imbalance, building the shares, and validating and using them. Section&nbsp;6
        summarizes which approach to use in which situation.</p>
    </div>
    <div class="tiles">
      <div class="tile"><span class="k">{num(100 * IMB['prevalence'], 1)}%</span><span class="l">of respondents report carrying a weapon, against {num(100 * m['true_rate_nonresp'], 1)}% of those who skipped the question</span></div>
      <div class="tile"><span class="k hot">{num(IMB['lift_over_baseline'], 0)}&times;</span><span class="l">the PR-AUC of random ranking ({num(a[sel]['test_pr_auc'], 2)} against {num(a['baseline']['test_pr_auc'], 3)})</span></div>
      <div class="tile"><span class="k">{num(sh[R]['bias_pp'], 2)} &rarr; {num(sh[CAL]['bias_pp'], 2)}</span><span class="l">error in the overall share, in percentage points, from respondents only to filled in</span></div>
      <div class="tile"><span class="k alt">{num(sh[R]['slope'], 2)} &rarr; {num(sh[CAL]['slope'], 2)}</span><span class="l">second-stage coefficient, from respondents only to filled in, when the true coefficient is 1</span></div>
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
        of {num(100 * IMB['prevalence'], 1)} percent.</p>
      <p>Whether a student answers depends on their observed characteristics: students whose other
        answers indicate a higher risk skip the question more often. As a result,
        {num(100 * m['true_rate_nonresp'], 1)} percent of the students who skip it carry a weapon,
        against {num(100 * IMB['prevalence'], 1)} percent of those who answer, and the share among
        respondents understates the true share of {num(100 * m['true_rate_all'], 1)} percent. Given
        the observed characteristics, however, answering does not depend on the answer itself,
        i.e., the answers are missing at random. Filling in the gaps relies on this assumption, and
        Section&nbsp;5 discusses what happens when it fails.</p>
      <p>The quantity of interest is the share of yes answers in each school, grade, and gender
        cell, which in a peer-effects design would measure a student's exposure to peers who carry
        weapons. The prediction therefore does not need to be correct for each individual student,
        but it needs to reproduce the share in each cell. Because school sizes differ, some cells
        are too small for their share to be measured with any precision.</p>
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
            <td class="name">Enter the outcome linearly, with moderate coefficients. They also drive whether a student answers.</td></tr>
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
        the simulated questionnaire are missing far more often. If all features were missing at
        the same average rate, about {round(100 * flat_any_missing(cfg, m))} percent of students
        would lack at least one of the {m['n_region_features']} core variables, and the results
        would largely reflect the quality of the imputation rather than the method. With the rates
        above, {round(100 * m['any_region_missing'])} percent of students lack at least one of
        them.</p>
      <p>I fill in the missing values with iterative imputation, in which each feature is
        regressed on all other features with a Ridge regression, and the procedure is repeated
        until the imputed values stabilize. The outcome is never included in the imputation model.
        Including it would write information on the answer into the features of the students who
        did not answer, and the model would appear to predict well for reasons that do not carry
        over to real data. The imputer is fitted once on all respondents and then applied, without
        refitting, to the non-respondents. Because it is fitted before the split into training and
        test samples, test observations contribute to the imputation through their features, which
        makes the test metrics slightly optimistic.</p>
      <p>For gradient-boosted trees, this step is not strictly necessary, since XGBoost assigns
        missing values a default direction at each split. I keep it because the point about
        excluding the outcome applies to any model that requires complete data. The experiments in
        Part 2 of the script use mean imputation to keep the running time manageable.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">03</span>Step 2: Handling the imbalance</h2>
    <div class="narrow">
      <p>With {num(100 * IMB['prevalence'], 1)} percent of positive answers among respondents, a
        model that predicts no for every student is correct
        {round(100 * (1 - IMB['prevalence']))} percent of the time, and classifiers trained on
        such data tend to assign low probabilities to almost everyone. Three responses are common:
        doing nothing, weighting the positive cases more heavily in the loss function, and
        rebalancing the training data with SMOTE. To compare them, I train the same model with the
        same hyperparameters on each of the {W(S)} simulated surveys, and vary only the treatment of
        the imbalance (Table&nbsp;2).</p>
      <p>I report two measures of performance. The area under the precision-recall curve
        (PR-AUC) measures how well the model ranks students by their risk, independently of any
        cutoff, and is more informative than the ROC curve when positive cases are rare (Saito
        &amp; Rehmsmeier, 2015). Recall at a cutoff of 0.5 measures the share of positive students
        whose predicted probability exceeds 0.5, the default rule for classifying a student as
        positive.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 2: Four treatments of the imbalance, averaged over {S} surveys</caption>
        <thead><tr><th>treatment</th><th>PR-AUC</th><th>ROC-AUC</th><th>recall @0.5</th><th>precision @0.5</th><th>classified positive</th><th>mean probability</th></tr></thead>
        <tbody>{arm_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Average over {S} independently simulated surveys, with the
      range across surveys in small print. In each survey, the model is trained on three quarters of
      the respondents and evaluated on the rest. All four rows use the same XGBoost hyperparameters.
      &ldquo;SMOTE, ratio 0.3&rdquo; oversamples the positive class to 30 percent of the size of the
      negative class; &ldquo;SMOTE, balanced&rdquo; to equal size. The last column is the mean
      predicted probability in the evaluation sample, whose observed share of positives is
      {num(nothing['observed'], 3)} on average.</p>
    <figure class="wide">
      <p class="legend">
        <span><i class="l1"></i>PR-AUC</span>
        <span><i class="l2"></i>recall at the 0.5 cutoff</span>
      </p>
      <div class="plot" id="fig-arms"></div>
      <figcaption><b>Figure 1:</b> Ranking quality and recall at the default cutoff, by treatment
        of the imbalance. Averages of Table&nbsp;2.</figcaption>
    </figure>
    <div class="narrow">
      <p>The two measures move in opposite directions. Rebalancing the training data to equal
        shares raises recall at 0.5 from {num(nothing['recall_half'], 3)} to
        {num(smote_bal['recall_half'], 3)} on average, and raises it {surveys(n_recall_up)}. At the
        same time, PR-AUC falls from {num(nothing['pr_auc'], 3)} to {num(smote_bal['pr_auc'], 3)},
        and is lower than without any treatment {surveys(n_smote_bal_worse)}; with the milder ratio
        of 0.3, it is lower {surveys(n_smote_03_worse)}. Oversampling therefore does not improve the
        model's ability to distinguish positive from negative students. It raises the predicted
        probabilities of all students, so that more of them pass the cutoff of 0.5: the mean
        predicted probability rises from {num(nothing['mean_prob'], 3)} to
        {num(smote_bal['mean_prob'], 3)}, against an observed share of
        {num(nothing['observed'], 3)}. Class weighting
        has the same effect on recall, which rises to {num(weighting['recall_half'], 3)}, at a
        smaller cost in ranking: its PR-AUC is below that of the untreated model
        {surveys(n_weight_worse)}{w_less}.</p>
      <p>This mechanism reconciles the apparently contradictory findings in the literature.
        Campedelli et al. (2024) predict mafia infiltration of city councils, with 0.83 percent of
        positive cases, and report that recall rises from 0.72 to 0.96 when they rebalance the
        training data with ADASYN, a variant of SMOTE. Their aim is a list of councils to inspect,
        for which recall is the relevant measure, and their gain in recall corresponds to the
        first and last rows of Table&nbsp;2. Elor and Averbuch-Elor (2022) instead evaluate how well
        models rank observations, and find no gain from rebalancing for strong classifiers. Both
        results are consistent with the pattern above. For the purpose of this page, the
        important consequence is that after rebalancing, the predicted probabilities no longer
        estimate the chance of a yes answer, which matters in Section&nbsp;4.</p>
      <p>A natural follow-up question is whether oversampling becomes useful when the outcome is
        rarer, and more generally how the performance of the model changes with the share of
        positive cases. To answer both, I lower this share while holding the number of students
        fixed (Table&nbsp;3).</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 3: Performance as the outcome becomes rarer, averaged over {S} surveys</caption>
        <thead><tr><th>prevalence</th><th>positives</th><th>PR-AUC</th><th>ROC-AUC</th><th>lift</th><th>SMOTE / weighting</th></tr></thead>
        <tbody>{sweep_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Average over {S} surveys of about
      {round(s_hi['n']):,} respondents each, without missing features, with the range in small
      print. Prevalence and positives refer to respondents. PR-AUC, ROC-AUC and lift refer to the
      model with class weighting, evaluated on a quarter of the respondents. Lift is the share of
      positives among the students with the highest predicted risk, as many as there are positive
      cases, divided by the share of positives. The last column divides the PR-AUC with SMOTE (ratio
      0.3) by the PR-AUC with class weighting.</p>
    <div class="narrow">
      <p>The three measures of performance lead to different conclusions. Between
        {num(100 * s_hi['prevalence'], 1)} and {num(100 * s_lo['prevalence'], 1)} percent, PR-AUC
        falls from {num(s_hi['weighted'], 3)} to {num(s_lo['weighted'], 3)}. ROC-AUC, the
        probability that a randomly drawn positive student receives a higher predicted risk than a
        randomly drawn negative one, moves from {num(s_hi['roc_auc'], 3)} to
        {num(s_lo['roc_auc'], 3)}, and the lift from {num(s_hi['lift'], 1)} to
        {num(s_lo['lift'], 1)}. The fall in PR-AUC does not by itself mean that the model ranks
        students worse. The PR-AUC of random ranking equals the share of positive cases, so the
        scale of the measure shifts down with this share, and PR-AUC is not comparable across
        outcomes of different rarity.</p>
      <p>Regarding the choice of method, the PR-AUC with SMOTE is below that with class weighting
        {surveys(n_ratio_below[s_hi['level']])} at {num(100 * s_hi['prevalence'], 1)} percent and
        {surveys(n_ratio_below[s_lo['level']])} at {num(100 * s_lo['prevalence'], 1)} percent, with
        an average ratio of {num(s_hi['ratio'], 2)} and {num(s_lo['ratio'], 2)}. With fewer positive
        cases, the neighbours from which SMOTE interpolates are drawn from a smaller set, in a
        feature space that is {round(100 * m['noise_share'])} percent noise.</p>
      <p>Two practical points apply if oversampling is used nonetheless. First, the degree of
        oversampling is a hyperparameter. The common default rebalances the classes to equal
        shares, which in this sample would mean that most of the positive training cases are
        interpolated; when the ratio is tuned by cross-validation on the main survey, the search
        selects {IMB['smote_ratio']}. Second, SMOTENC has to be a step of the model pipeline
        rather than a preprocessing step applied to the whole sample. It is then applied only when
        the model is fitted, and every validation fold and the test sample keep the true share of
        positive cases. SMOTENC also treats school and grade as categorical, so that synthetic
        students are assigned an existing school and grade rather than an interpolated one.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, 'def arm_pipelines(y, cat_idx', 'def _draw').rstrip(), 'the four treatments')}
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">04</span>Step 3: From predictions to shares</h2>
    <div class="narrow">
      <p>The second stage requires the share of yes answers in each cell. Respondents keep their
        observed answer, and each non-respondent contributes a prediction. There are two ways to
        turn predictions into a share. The first, called classify and count in the quantification
        literature (Forman, 2008), classifies each non-respondent as yes or no at a threshold and
        counts the yes answers. The threshold is usually chosen so that the share of yes
        predictions among respondents matches their observed share. The second sums the predicted
        probabilities (Bella et al., 2010). If the probabilities are calibrated, i.e., if among
        students with a predicted probability of 0.1 about one in ten answers yes, their sum
        estimates the expected number of yes answers in any group.</p>
      <p>The probabilities produced by the model are not calibrated. Among respondents, the mean
        predicted probability of the selected model is {num(cal['raw'], 4)}, against an observed
        share of {num(cal['observed'], 4)}. As Table&nbsp;2 shows, class weighting and
        oversampling raise the level of the probabilities, but the untreated model is not
        calibrated either: its mean predicted probability of {num(nothing['mean_prob'], 3)} is
        below the observed share. I therefore recalibrate
        the probabilities with an isotonic regression of the observed answer on the predicted
        probability, which brings the mean to {num(cal['recalibrated'], 4)}. Wherever a
        recalibrated probability is later compared with the answers of the same respondents, the
        recalibration is estimated on the folds that exclude them.</p>
      <p>All predictions are cross-fitted. Each of {W(cfg['cv_folds'])} models is fitted on all but
        one fold of the respondents. Every respondent is predicted by the model that was not fitted
        on them, and every non-respondent by the average of the {W(cfg['cv_folds'])} models. The threshold
        for classify and count and the recalibration are therefore estimated from the same models
        that produce the predictions for non-respondents. Table&nbsp;4 compares the resulting
        shares with the true shares of all students.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, '#  From predictions to shares', 'def cell_shares').rstrip(), 'cross-fitting and recalibration')}
    <div class="tablewrap">
      <table class="data">
        <caption>Table 4: Cell shares compared with the true shares, averaged over {S} surveys</caption>
        <thead><tr><th>how the share is built</th><th>error in the overall share (pp)</th><th>correlation</th><th>RMSE (pp)</th><th>second-stage coefficient</th></tr></thead>
        <tbody>{share_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Average over {S} independently simulated surveys, with the
      range across surveys in small print. The true share of a cell is the share of yes answers among
      all its students, respondents and non-respondents. Correlation, root mean squared error (RMSE)
      and the second-stage coefficient are computed across cells with at least {cfg['min_cell_n']}
      students. The second-stage coefficient is the coefficient that a regression of an outcome on
      the estimated share recovers when the coefficient on the true share is one. The last row uses
      the probabilities from which the answers were simulated, which are unknown in practice.</p>
    <div class="narrow">
      <p>The share computed from respondents alone understates the true share by
        {num(abs(sh[R]['bias_pp']), 2)} percentage points on average, and understates it
        {surveys(n_resp_low)}, because respondents are less at risk than non-respondents. Summing
        the recalibrated probabilities reduces the error in the overall share to
        {num(sh[CAL]['bias_pp'], 2)} percentage points, and gives more accurate cell shares than
        classify and count {surveys(n_cal_beats_ccx)} (RMSE of {num(sh[CAL]['rmse_pp'], 2)} against
        {num(sh[CCX]['rmse_pp'], 2)} percentage points) and than the respondents-only share
        {surveys(n_cal_beats_resp)}. Summing the probabilities without recalibrating them shifts the
        overall share by {num(sh[RAW]['bias_pp'], 2)} percentage points.</p>
      <p>Filling in the gaps does not remove the bias from non-response entirely. Both ways of
        filling them in understate the share among non-respondents: in the main survey, the true
        share among the {nr['n']:,} students who skipped the question is {num(nr['true'], 4)},
        classify and count gives {num(nr['classify_count'], 4)}, and the sum of recalibrated
        probabilities gives {num(nr['sum_probs'], 4)}. I suspect the reason is that the model is
        fitted on respondents, who are less at risk, and the calibration is estimated on them as
        well, so that both are least reliable for the higher-risk students who skip the question.
        On the overall level, the two ways of filling in perform similarly
        ({num(sh[CCX]['bias_pp'], 2)} and {num(sh[CAL]['bias_pp'], 2)} percentage points). The
        advantage of summing probabilities lies in the cell shares. Counting labels is only
        unbiased for groups whose share of positive cases equals the share at which the threshold
        was set (Forman, 2008), and cell shares vary. When the threshold is computed from the fold
        models but applied to a model refitted on all respondents, which is stronger than the fold
        models, the error grows further (second row of Table&nbsp;4).</p>
    </div>
    <figure>
      <div class="plot" id="fig-cells"></div>
      <figcaption><b>Figure 2:</b> True and estimated share of yes answers by school, grade, and
        gender cell in the main survey, with the gaps filled by recalibrated probabilities. One point
        per cell with at least {cfg['min_cell_n']} students; marker area is proportional to cell
        size.</figcaption>
    </figure>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">05</span>Step 4: Validating and using the shares</h2>
    <div class="narrow">
      <p>In real data, the true answers of non-respondents are unknown, and the predictions can
        only be checked against the respondents. For each cell, I compare the share predicted for
        its respondents, from probabilities that are predicted and recalibrated out of fold, with
        their observed share. Across the
        {val['n_cells']:,} cells with at least {val['min_n']} respondents, a regression of the
        observed on the predicted share has a slope of {num(val['slope'], 2)} and an intercept of
        {num(val['intercept'], 4)}, against one and zero for predictions that are correct on
        average. The correlation between the two is {num(val['corr'], 3)}. Its maximum is not one,
        because observed shares in small cells are noisy, and there is no simple formula for it: a
        model that uses each student's own characteristics can predict part of that noise.</p>
    </div>
    {codeblock('py', 'code/imbalanced_prediction_demo.py', slice_src(PY_SRC, '#  With real data, the predictions', '# =====').rstrip(), 'the check that needs no true shares')}
    <div class="narrow">
      <p>The share is then used as a regressor, and the prediction error it carries affects the
        second stage. The last column of Table&nbsp;4 reports the coefficient that a second-stage
        regression recovers when the true coefficient on the share is one. With the
        respondents-only share it is {num(sh[R]['slope'], 2)}, because shares computed from fewer
        students are noisier, and with classify and count it is {num(sh[CCX]['slope'], 2)}. With the
        sum of recalibrated probabilities it is {num(sh[CAL]['slope'], 2)}, between
        {num(sh[CAL]['slope_min'], 2)} and {num(sh[CAL]['slope_max'], 2)} across surveys. This is
        what one would expect. When the probabilities are calibrated, the error in the filled-in
        share is uncorrelated with the share itself, a form of measurement error known as Berkson
        error, which does not bias the coefficient of a linear regression. Counting labels, or
        dropping the non-respondents, produces errors that are correlated with the estimated share
        and attenuate the coefficient.</p>
      <p>An unbiased coefficient is not the same as valid inference. The filled-in share is
        estimated, and standard errors in the second stage that treat it as data are too small.
        Battaglia et al. (2024) derive bias corrections and valid confidence intervals for
        regressions on variables generated by machine learning, including imputed labels as here.
        At a minimum, the standard errors should account for the first stage, for example by
        bootstrapping the whole pipeline, with schools resampled as clusters and the imputation and
        the model refitted in each draw.</p>
      <p>The approach as a whole rests on the assumption that, given the observed characteristics,
        whether a student answers does not depend on the answer itself. For a question on carrying
        weapons, this is a strong assumption: students who carry weapons may skip the question
        because they do. In that case, no prediction from observed characteristics recovers the
        true share, and the simulation, which imposes the assumption, cannot detect the problem. A
        transparent complement is to report bounds that do not rely on the assumption (Manski,
        1989). Setting every missing answer to no gives a lower bound on the overall share, and
        setting every missing answer to yes gives an upper bound. In the main survey, these bounds
        are {num(100 * lo_bound, 1)} and {num(100 * hi_bound, 1)} percent. With a third of answers
        missing and a rare outcome, they are wide, which itself shows how much the filled-in share
        relies on the assumption.</p>
      <p>Finally, because the data are simulated, the feature importances can be compared with
        the roles assigned in the simulation (Table&nbsp;5). Of the fifteen most important features,
        {round(100 * IMB['importance_hit_rate'])} percent are signal variables or cell identifiers,
        in a feature space in which {round(100 * m['noise_share'])} percent of the variables are
        noise.</p>
    </div>
    <div class="tablewrap">
      <table class="data">
        <caption>Table 5: Most important features and their role in the simulation</caption>
        <thead><tr><th>feature</th><th>importance (gain)</th><th>role</th></tr></thead>
        <tbody>{imp_rows}</tbody>
      </table>
    </div>
    <p class="sub tnote"><i>Notes:</i> Gain importance averaged over the {cfg['cv_folds']} fold
      models of the main survey.</p>
    <div class="narrow">
      <p>The importance of the school identifier raises a concern for applications. When school
        enters the model as a predictor, the predicted answers of all non-respondents in a school
        shift together with the estimated school effect, so that part of the variation in predicted
        shares across schools comes from the model rather than from the students. The concern is
        smaller when the second stage compares cohorts within the same school, as in the design of
        Hoxby (2000), since school fixed effects absorb any shift common to all cohorts of a school.
        A simple check is to re-estimate the model without the cell identifiers and compare the
        predicted shares.</p>
    </div>
  </div></section>

  <section class="band"><div class="wrap">
    <h2><span class="num">06</span>Which approach to use</h2>
    <div class="narrow">
      <p>Table&nbsp;6 summarizes the recommendations of the previous sections.</p>
    </div>
    <div class="tablewrap">
      <table class="data cmp">
        <caption>Table 6: Recommended approach by situation</caption>
        <thead><tr><th>Situation</th><th>Approach</th><th>Reason</th></tr></thead>
        <tbody>
          <tr><td class="name">The predictions are used to select individuals, and a false positive is cheap</td>
            <td class="name">Oversampling or class weighting, evaluated by recall</td>
            <td class="name">Both raise predicted probabilities, which increases recall at a fixed cutoff</td></tr>
          <tr><td class="name">The predictions are aggregated into a share or used as a regressor</td>
            <td class="name">Sum of recalibrated probabilities, rather than classify and count</td>
            <td class="name">Calibrated probabilities estimate the expected number of positives in any group, while a threshold is only right for groups with the share at which it was set</td></tr>
          <tr><td class="name">The probabilities come from a rebalanced or boosted model</td>
            <td class="name">Recalibration on out-of-fold predictions before using them as probabilities</td>
            <td class="name">Rebalancing shifts the level of the predicted probabilities, and here even the untreated model is not calibrated</td></tr>
          <tr><td class="name">The model is distance-based, such as k-nearest neighbours or a support vector machine</td>
            <td class="name">Oversampling</td>
            <td class="name">These models need enough positive cases close to each other to separate them from negative cases</td></tr>
          <tr><td class="name">The model is a gradient-boosted tree or a random forest</td>
            <td class="name">No treatment, or class weighting</td>
            <td class="name">Trees can isolate small regions of the feature space from few positive cases</td></tr>
          <tr><td class="name">Many features are unrelated to the outcome</td>
            <td class="name">Reducing the feature set before any oversampling</td>
            <td class="name">SMOTE computes distances over all features, so noise variables make its synthetic cases uninformative</td></tr>
          <tr><td class="name">Oversampling is used</td>
            <td class="name">A ratio tuned by cross-validation, with resampling inside the pipeline</td>
            <td class="name">Full rebalancing is rarely optimal, and resampling before the split leaks information into the validation folds</td></tr>
          <tr><td class="name">The positive class is below 1 percent</td>
            <td class="name">PR-AUC reported together with ROC-AUC and lift</td>
            <td class="name">PR-AUC falls with the share of positive cases, so it is not comparable across outcomes of different rarity</td></tr>
          <tr><td class="name">The predicted share is used as a regressor</td>
            <td class="name">A bias correction for generated regressors, or at least a bootstrap of the whole pipeline</td>
            <td class="name">Standard errors that ignore the first stage are too small, and shares built from labels or from respondents only also bias the coefficient</td></tr>
          <tr><td class="name">Whether a person answers may depend on the answer itself</td>
            <td class="name">Bounds on the share, reported next to the filled-in estimate</td>
            <td class="name">No prediction from observed characteristics corrects this kind of selection</td></tr>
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
        {round(IMB['runtime_sec'] / 60)}&nbsp;minutes: the pipeline on one survey of {m['n']:,}
        simulated students with {m['n_features']} features, followed by the experiments in
        Tables&nbsp;2 to 4 on {S} further surveys. Change <code class="inline">seeds</code> in
        <code class="inline">CFG</code> to run them on fewer or more surveys. All numbers on this
        page are read from the results file the script writes.</p>
    </div>
  </div></section>
"""

    data = datablock("d-imb", {
        "arms": [{"label": r["arm"],
                  "sub": f"classified positive {100 * r['flagged']:.2f}%",
                  "a": r["pr_auc"], "b": r["recall_half"]}
                 for r in IMB["experiment_arms"]],
        "cells": cl,
    })
    script = """<script>
(function () {
  var d = Lab.data('d-imb');
  Lab.fig('fig-arms', 'pairedBars', {
    id: 'ar', rows: d.arms, aLabel: 'PR-AUC', bLabel: 'recall @0.5', padL: 190,
    xlab: 'average over the simulated surveys',
    alt: 'Recall at the default cutoff rises with rebalancing while PR-AUC falls.'
  });
  Lab.fig('fig-cells', 'scatter', {
    x: d.cells.true, y: d.cells.est, size: d.cells.n, lo: 0,
    xlab: 'true share in the cell', ylab: 'estimated share in the cell',
    tickDigits: 2,
    annot: ['correlation ' + Lab.fmt(d.cells.corr, 3),
            'second-stage coefficient ' + Lab.fmt(d.cells.slope, 2)],
    alt: 'Estimated against true cell shares, with larger cells closer to the 45-degree line.'
  });
})();
</script>"""
    return body, data + "\n" + LAB_JS + "\n" + script


def flat_any_missing(cfg, m):
    """Share of students who would miss at least one core item if every
    feature were missing at the flat average rate: half the students face
    0.5 x the rate per item, half 1.5 x."""
    r, k = cfg["missing_rate"], m["n_region_features"]
    return 0.5 * ((1 - (1 - 0.5 * r) ** k) + (1 - (1 - 1.5 * r) ** k))


def main():
    idx = build_index()
    hte_body, hte_data = build_hte()
    imb_body, imb_data = build_imb()

    # GitHub Pages serves index.html as is, so it must be a full document:
    # without a doctype and viewport tag, phones show it as a shrunken
    # desktop page. `overview.html` is the same page, kept because the
    # sibling pages link back to it.
    (HERE / "index.html").write_text(
        page("Methods Lab", "home", idx, standalone=True))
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
