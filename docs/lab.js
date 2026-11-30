/* =====================================================================
   Methods Lab — figures
   Small SVG drawing helpers. Every figure is built from the JSON the demo
   scripts write, so the numbers on the page are the numbers the code
   produced. No chart library: these plots are typographic objects that
   take their type and colour from the page's own tokens, resolved at draw
   time and redrawn when the theme changes.
   ===================================================================== */
(function () {
  "use strict";

  var NS = "http://www.w3.org/2000/svg";
  var figures = [];
  var tip;
  var P;

  function palette() {
    var cs = getComputedStyle(document.body);
    function g(n, fb) { return (cs.getPropertyValue("--" + n) || "").trim() || fb; }
    return {
      s1: g("s1", "#A51C30"), s2: g("s2", "#1766AE"),
      grid: g("grid", "#DFDCD5"), ghost: g("ghost", "#ACA69B"),
      ink: g("ink", "#22211F"), muted: g("muted", "#6B6861"),
      paper: g("paper", "#F1F0ED"), card: g("card", "#FDFDFB"),
      hairline: g("hairline", "#DCD9D2"),
      mono: g("mono", 'ui-monospace, Menlo, monospace')
    };
  }

  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    if (attrs) for (var k in attrs) {
      if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    }
    if (parent) parent.appendChild(n);
    return n;
  }

  function text(parent, x, y, str, opt) {
    opt = opt || {};
    var t = el("text", {
      x: x, y: y,
      "text-anchor": opt.anchor || "start",
      "font-family": P.mono,
      "font-size": opt.size || 11,
      "font-weight": opt.weight || 400,
      fill: opt.fill || P.muted,
      transform: opt.transform || null
    }, parent);
    t.textContent = str;
    return t;
  }

  function svg(host, w, h, label) {
    host.textContent = "";
    return el("svg", {
      viewBox: "0 0 " + w + " " + h,
      role: "img",
      "aria-label": label || "",
      preserveAspectRatio: "xMidYMid meet"
    }, host);
  }

  function fmt(v, d) {
    d = d === undefined ? 2 : d;
    var s = Number(v).toFixed(d);
    return /^-0\.?0*$/.test(s) ? (0).toFixed(d) : s;
  }

  /* --- hover tooltip ------------------------------------------------- */
  function ensureTip() {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "tip";
      tip.hidden = true;
      document.body.appendChild(tip);
    }
    return tip;
  }

  function hoverable(node, label) {
    var t = ensureTip();
    function show(e) {
      t.textContent = label;
      t.hidden = false;
      var pad = 14, r = t.getBoundingClientRect();
      var x = e.clientX + pad, y = e.clientY + pad;
      if (x + r.width > window.innerWidth - 8) x = Math.max(8, e.clientX - r.width - pad);
      if (y + r.height > window.innerHeight - 8) y = Math.max(8, e.clientY - r.height - pad);
      t.style.left = x + "px";
      t.style.top = y + "px";
    }
    node.addEventListener("pointerenter", show);
    node.addEventListener("pointermove", show);
    node.addEventListener("pointerleave", function () { t.hidden = true; });
    node.setAttribute("style", "cursor:crosshair");
    el("title", null, node).textContent = label;
  }

  function niceTicks(lo, hi, count) {
    var span = hi - lo;
    if (!(span > 0)) return [lo];
    var step = Math.pow(10, Math.floor(Math.log10(span / count)));
    var err = (span / count) / step;
    if (err >= 7.5) step *= 10; else if (err >= 3.5) step *= 5; else if (err >= 1.5) step *= 2;
    var out = [], v = Math.ceil(lo / step) * step;
    for (; v <= hi + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : v);
    return out;
  }

  /* =================================================================
     Forest plot — point estimate with a 95% interval per row, an
     optional truth marker (hollow diamond, second series) and an
     optional dashed reference line.
     ================================================================= */
  function forest(host, spec) {
    var rows = spec.rows;
    var W = 760, padL = spec.padL || 118, padR = 70, padT = 40;
    var rowH = 44, bottom = padT + rows.length * rowH - 12;
    var H = bottom + 48;
    var s = svg(host, W, H, spec.alt);
    var lo = Infinity, hi = -Infinity;
    rows.forEach(function (r) {
      lo = Math.min(lo, r.est - 1.96 * r.se);
      hi = Math.max(hi, r.est + 1.96 * r.se);
      if (r.truth !== undefined) { lo = Math.min(lo, r.truth); hi = Math.max(hi, r.truth); }
    });
    if (spec.ref !== undefined) { lo = Math.min(lo, spec.ref); hi = Math.max(hi, spec.ref); }
    var span = (hi - lo) || 1;
    lo -= span * 0.14; hi += span * 0.14;
    var x = function (v) { return padL + (v - lo) / (hi - lo) * (W - padL - padR); };

    niceTicks(lo, hi, 6).forEach(function (t) {
      el("line", { x1: x(t), x2: x(t), y1: padT - 14, y2: bottom, stroke: P.grid, "stroke-width": 1 }, s);
      text(s, x(t), bottom + 16, fmt(t, 1), { anchor: "middle", size: 10.5 });
    });
    if (lo < 0 && hi > 0) {
      el("line", { x1: x(0), x2: x(0), y1: padT - 14, y2: bottom, stroke: P.ink,
        "stroke-width": 1, "stroke-dasharray": "2 3", opacity: 0.5 }, s);
    }
    if (spec.ref !== undefined) {
      el("line", { x1: x(spec.ref), x2: x(spec.ref), y1: padT - 14, y2: bottom,
        stroke: P.s2, "stroke-width": 1.5, "stroke-dasharray": "5 4" }, s);
      text(s, x(spec.ref), padT - 20, spec.refLabel, { anchor: "middle", size: 10, fill: P.s2 });
    }

    rows.forEach(function (r, i) {
      var y = padT + i * rowH + 8;
      var strong = r.p !== undefined && r.p < 0.05;
      text(s, padL - 14, y + 4, r.label, { anchor: "end", size: 11.5,
        fill: strong ? P.ink : P.muted, weight: strong ? 600 : 400 });
      var g = el("g", null, s);
      var opa = strong ? 1 : 0.62;
      el("line", { x1: x(r.est - 1.96 * r.se), x2: x(r.est + 1.96 * r.se), y1: y, y2: y,
        stroke: P.s1, "stroke-width": 2, "stroke-linecap": "round", opacity: opa }, g);
      [-1, 1].forEach(function (k) {
        var cx = x(r.est + k * 1.96 * r.se);
        el("line", { x1: cx, x2: cx, y1: y - 5, y2: y + 5, stroke: P.s1,
          "stroke-width": 2, "stroke-linecap": "round", opacity: opa }, g);
      });
      el("circle", { cx: x(r.est), cy: y, r: 4.6, fill: P.s1, stroke: P.paper, "stroke-width": 2 }, g);
      hoverable(g, r.label + "\nestimate " + fmt(r.est, 3) + "\nSE       " + fmt(r.se, 3) +
        (r.p !== undefined ? "\np        " + (r.p < 1e-4 ? "<0.0001" : fmt(r.p, 4)) : "") +
        (r.truth !== undefined ? "\ntruth    " + fmt(r.truth, 3) : ""));
      if (r.truth !== undefined) {
        var tx = x(r.truth), d = 5.2;
        var dm = el("polygon", {
          points: [tx + "," + (y - d), (tx + d) + "," + y, tx + "," + (y + d), (tx - d) + "," + y].join(" "),
          fill: P.paper, stroke: P.s2, "stroke-width": 1.8
        }, s);
        hoverable(dm, r.label + "\ntrue value " + fmt(r.truth, 3));
      }
      var stars = r.p === undefined ? "" : (r.p < 0.01 ? " ***" : r.p < 0.05 ? " **" : r.p < 0.1 ? " *" : "");
      text(s, W - padR + 10, y + 4, fmt(r.est, 2) + stars,
        { size: 11, fill: strong ? P.s1 : P.muted });
    });
    text(s, W - padR, H - 8, spec.xlab, { anchor: "end", size: 10 });
  }

  /* =================================================================
     Horizontal bars, one series. A ghosted row is hatched and labelled,
     so it reads as "set apart" without needing a second hue.
     ================================================================= */
  function barsH(host, spec) {
    var rows = spec.rows;
    var W = 700, padL = spec.padL || 112, padR = 104, padT = 22;
    var rowH = 34, bottom = padT + rows.length * rowH - 8;
    var H = bottom + 34;
    var s = svg(host, W, H, spec.alt);
    var pid = "hatch-" + (spec.id || "a");
    var hatch = el("pattern", { id: pid, width: 5, height: 5,
      patternTransform: "rotate(45)", patternUnits: "userSpaceOnUse" },
      el("defs", null, s));
    el("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: P.ghost, "stroke-width": 2.4 }, hatch);

    var hi = spec.max !== undefined ? spec.max
      : Math.max.apply(null, rows.map(function (r) { return r.v; })) * 1.02;
    var x = function (v) { return padL + v / hi * (W - padL - padR); };
    niceTicks(0, hi, 5).forEach(function (t) {
      el("line", { x1: x(t), x2: x(t), y1: padT - 8, y2: bottom, stroke: P.grid, "stroke-width": 1 }, s);
      text(s, x(t), bottom + 16, fmt(t, spec.tickDigits === undefined ? 1 : spec.tickDigits),
        { anchor: "middle", size: 10.5 });
    });
    rows.forEach(function (r, i) {
      var y = padT + i * rowH, bh = 13;
      text(s, padL - 12, y + bh / 2 + 4, r.label, { anchor: "end", size: 11.5,
        fill: r.ghost ? P.muted : P.ink, weight: r.ghost ? 400 : 500 });
      var g = el("g", null, s);
      el("rect", { x: padL, y: y, width: Math.max(2, x(r.v) - padL), height: bh, rx: 3,
        fill: r.ghost ? "url(#" + pid + ")" : P.s1,
        stroke: r.ghost ? P.ghost : "none", "stroke-width": r.ghost ? 1 : 0 }, g);
      hoverable(g, r.label + "\n" + fmt(r.v, 3) + (r.note ? "\n" + r.note : ""));
      text(s, x(r.v) + 8, y + bh / 2 + 4, fmt(r.v, spec.digits === undefined ? 2 : spec.digits),
        { size: 11, fill: r.ghost ? P.muted : P.s1 });
      if (r.right) text(s, W - 6, y + bh / 2 + 4, r.right, { anchor: "end", size: 10 });
    });
    if (spec.xlab) text(s, padL, H - 4, spec.xlab, { size: 10 });
  }

  /* =================================================================
     Paired bars — two series per category, 2px surface gap between them.
     ================================================================= */
  function pairedBars(host, spec) {
    var rows = spec.rows, W = 700, padL = spec.padL || 150, padR = 74, padT = 18;
    var groupH = 56, bottom = padT + rows.length * groupH - 12;
    var H = bottom + 32;
    var s = svg(host, W, H, spec.alt);
    var pid = "hatchp-" + (spec.id || "a");
    var hp = el("pattern", { id: pid, width: 5, height: 5, patternTransform: "rotate(45)",
      patternUnits: "userSpaceOnUse" }, el("defs", null, s));
    el("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: P.ghost, "stroke-width": 2.4 }, hp);

    var hi = Math.max.apply(null, rows.map(function (r) { return Math.max(r.a, r.b); }));
    hi = Math.ceil(hi * 20) / 20;
    var x = function (v) { return padL + v / hi * (W - padL - padR); };
    niceTicks(0, hi, 5).forEach(function (t) {
      el("line", { x1: x(t), x2: x(t), y1: padT - 6, y2: bottom, stroke: P.grid, "stroke-width": 1 }, s);
      text(s, x(t), bottom + 16, fmt(t, 2), { anchor: "middle", size: 10.5 });
    });
    rows.forEach(function (r, i) {
      var y0 = padT + i * groupH;
      text(s, padL - 12, y0 + 16, r.label, { anchor: "end", size: 11.5,
        fill: r.ghost ? P.muted : P.ink, weight: r.ghost ? 400 : 600 });
      if (r.sub) text(s, padL - 12, y0 + 31, r.sub, { anchor: "end", size: 9.5 });
      if (r.ghost) {
        // one hatched bar: a reference level, not a third series
        var g0 = el("g", null, s), y = y0 + 12, bh = 12;
        el("rect", { x: padL, y: y, width: Math.max(2, x(r.b) - padL), height: bh, rx: 3,
          fill: "url(#" + pid + ")", stroke: P.ghost, "stroke-width": 1 }, g0);
        hoverable(g0, r.label + "\n" + fmt(r.b, 3));
        text(s, x(r.b) + 7, y + bh / 2 + 4, fmt(r.b, 3), { size: 10.5, fill: P.muted });
        return;
      }
      [["a", P.s1, spec.aLabel], ["b", P.s2, spec.bLabel]].forEach(function (p, j) {
        var v = r[p[0]], y = y0 + 4 + j * 16, bh = 12;
        var g = el("g", null, s);
        el("rect", { x: padL, y: y, width: Math.max(2, x(v) - padL), height: bh, rx: 3, fill: p[1] }, g);
        hoverable(g, r.label + "\n" + p[2] + " " + fmt(v, 3));
        text(s, x(v) + 7, y + bh / 2 + 4, fmt(v, 3), { size: 10.5, fill: p[1] });
      });
    });
    if (spec.xlab) text(s, padL, H - 4, spec.xlab, { size: 10 });
  }

  /* =================================================================
     Scatter against a 45-degree line.
     ================================================================= */
  function scatter(host, spec) {
    // square drawing area, so the 45-degree reference line really is at 45 degrees
    var padL = 64, padR = 26, padT = 24, padB = 56;
    var W = 600, H = (W - padL - padR) + padT + padB;
    var s = svg(host, W, H, spec.alt);
    var xs = spec.x, ys = spec.y;
    var lo = spec.lo !== undefined ? spec.lo
      : Math.min(Math.min.apply(null, xs), Math.min.apply(null, ys));
    var hi = spec.hi !== undefined ? spec.hi
      : Math.max(Math.max.apply(null, xs), Math.max.apply(null, ys));
    var padv = ((hi - lo) || 1) * 0.07; lo -= padv; hi += padv;
    var X = function (v) { return padL + (v - lo) / (hi - lo) * (W - padL - padR); };
    var Y = function (v) { return H - padB - (v - lo) / (hi - lo) * (H - padT - padB); };
    var td = spec.tickDigits === undefined ? 1 : spec.tickDigits;

    niceTicks(lo, hi, 5).forEach(function (t) {
      el("line", { x1: X(t), x2: X(t), y1: padT, y2: H - padB, stroke: P.grid, "stroke-width": 1 }, s);
      el("line", { x1: padL, x2: W - padR, y1: Y(t), y2: Y(t), stroke: P.grid, "stroke-width": 1 }, s);
      text(s, X(t), H - padB + 16, fmt(t, td), { anchor: "middle", size: 10.5 });
      text(s, padL - 8, Y(t) + 3.5, fmt(t, td), { anchor: "end", size: 10.5 });
    });
    el("line", { x1: X(lo), y1: Y(lo), x2: X(hi), y2: Y(hi), stroke: P.ghost,
      "stroke-width": 1.5, "stroke-dasharray": "5 4" }, s);
    text(s, X(hi) - 8, Y(hi) + 18, "45°", { anchor: "end", size: 10, fill: P.ghost });

    var sizes = spec.size;
    for (var i = 0; i < xs.length; i++) {
      var r = sizes ? 1.6 + Math.sqrt(sizes[i]) * 0.4 : 2.6;
      var c = el("circle", { cx: X(xs[i]), cy: Y(ys[i]), r: r, fill: P.s1,
        "fill-opacity": sizes ? 0.32 : 0.3, stroke: P.s1, "stroke-width": 0.7,
        "stroke-opacity": 0.45 }, s);
      if (xs.length <= 900) {
        hoverable(c, (spec.xlab || "x") + "\n  " + fmt(xs[i], 3) + "\n" +
          (spec.ylab || "y") + "\n  " + fmt(ys[i], 3) + (sizes ? "\nn = " + sizes[i] : ""));
      }
    }
    text(s, (padL + W - padR) / 2, H - 8, spec.xlab, { anchor: "middle", size: 11 });
    text(s, 15, (padT + H - padB) / 2, spec.ylab,
      { anchor: "middle", size: 11, transform: "rotate(-90 15 " + ((padT + H - padB) / 2) + ")" });
    // top-left: the data runs bottom-left to top-right, so this corner is free
    (spec.annot || []).forEach(function (line, k) {
      text(s, padL + 12, padT + 18 + k * 16, line,
        { size: 10.5, fill: k === 0 ? P.ink : P.muted, weight: k === 0 ? 600 : 400 });
    });
  }

  /* =================================================================
     Two overlaid density histograms with threshold rules.
     ================================================================= */
  function histPair(host, spec) {
    var W = 700, H = 340, padL = 58, padR = 22, padT = 46, padB = 52;
    var s = svg(host, W, H, spec.alt);
    var bins = spec.bins, a = spec.a, b = spec.b;

    // A rare positive class puts a huge spike in the first bin, which
    // flattens everything the reader came to see. Scale to the rest of
    // the distribution and mark the clipped bars with their true height.
    var all = a.concat(b).slice().sort(function (p, q) { return q - p; });
    var cap = (all[0] > 2.5 * all[1]) ? all[1] * 1.18 : all[0] * 1.06;
    var clipped = all[0] > cap;

    var X = function (v) { return padL + (v - bins[0]) / (bins[bins.length - 1] - bins[0]) * (W - padL - padR); };
    var Y = function (v) { return H - padB - Math.min(v, cap) / cap * (H - padT - padB); };

    niceTicks(0, cap, 4).forEach(function (t) {
      el("line", { x1: padL, x2: W - padR, y1: Y(t), y2: Y(t), stroke: P.grid, "stroke-width": 1 }, s);
      text(s, padL - 8, Y(t) + 3.5, fmt(t, 0), { anchor: "end", size: 10.5 });
    });
    niceTicks(bins[0], bins[bins.length - 1], 6).forEach(function (t) {
      text(s, X(t), H - padB + 16, fmt(t, 1), { anchor: "middle", size: 10.5 });
    });

    [[a, P.s1, spec.aLabel], [b, P.s2, spec.bLabel]].forEach(function (p) {
      var d = "M" + X(bins[0]) + "," + Y(0);
      for (var i = 0; i < p[0].length; i++) {
        d += "L" + X(bins[i]) + "," + Y(p[0][i]) + "L" + X(bins[i + 1]) + "," + Y(p[0][i]);
      }
      d += "L" + X(bins[bins.length - 1]) + "," + Y(0) + "Z";
      el("path", { d: d, fill: p[1], "fill-opacity": 0.17, stroke: p[1], "stroke-width": 1.6 }, s);
      // mark any bar the axis had to cut off
      for (var j = 0; j < p[0].length; j++) {
        if (p[0][j] > cap) {
          var cx = (X(bins[j]) + X(bins[j + 1])) / 2;
          text(s, cx, padT - 4, "\u2191 " + fmt(p[0][j], 0),
            { anchor: "middle", size: 9.5, fill: p[1] });
        }
      }
    });

    // Threshold rules: the left one labels leftwards, the right one
    // rightwards, and they sit on different lines, so they cannot collide
    // however the thresholds happen to fall.
    var rules = (spec.rules || []).slice().sort(function (p, q) { return p.at - q.at; });
    rules.forEach(function (r, i) {
      var ly = padT - 20 + i * 13;
      el("line", { x1: X(r.at), x2: X(r.at), y1: ly + 2, y2: H - padB,
        stroke: r.color || P.ink, "stroke-width": 1.5, "stroke-dasharray": r.dash || "4 3" }, s);
      var left = (i === 0 && rules.length > 1);
      text(s, X(r.at) + (left ? -7 : 7), ly, r.label,
        { size: 10, anchor: left ? "end" : "start", fill: r.color || P.ink });
    });

    text(s, (padL + W - padR) / 2, H - 8, spec.xlab, { anchor: "middle", size: 11 });
    text(s, 14, (padT + H - padB) / 2, spec.ylab + (clipped ? " (axis cut)" : ""),
      { anchor: "middle", size: 11, transform: "rotate(-90 14 " + ((padT + H - padB) / 2) + ")" });
  }

  /* =================================================================
     Calibration — binned predicted vs observed, two series.
     ================================================================= */
  function calibration(host, spec) {
    var padL = 64, padR = 24, padT = 22, padB = 56;
    var W = 560, H = (W - padL - padR) + padT + padB;   // square: a calibration plot needs it
    var s = svg(host, W, H, spec.alt);
    var hi = 0;
    spec.series.forEach(function (ser) {
      hi = Math.max(hi, Math.max.apply(null, ser.pred), Math.max.apply(null, ser.obs));
    });
    hi = Math.min(1, hi * 1.12);
    var X = function (v) { return padL + v / hi * (W - padL - padR); };
    var Y = function (v) { return H - padB - v / hi * (H - padT - padB); };
    niceTicks(0, hi, 5).forEach(function (t) {
      el("line", { x1: X(t), x2: X(t), y1: padT, y2: H - padB, stroke: P.grid, "stroke-width": 1 }, s);
      el("line", { x1: padL, x2: W - padR, y1: Y(t), y2: Y(t), stroke: P.grid, "stroke-width": 1 }, s);
      text(s, X(t), H - padB + 16, fmt(t, 2), { anchor: "middle", size: 10.5 });
      text(s, padL - 8, Y(t) + 3.5, fmt(t, 2), { anchor: "end", size: 10.5 });
    });
    el("line", { x1: X(0), y1: Y(0), x2: X(hi), y2: Y(hi), stroke: P.ghost,
      "stroke-width": 1.5, "stroke-dasharray": "5 4" }, s);
    text(s, X(hi) - 8, Y(hi) + 18, "perfect", { anchor: "end", size: 10, fill: P.ghost });
    spec.series.forEach(function (ser, j) {
      var col = j === 0 ? P.s1 : P.s2;
      var d = ser.pred.map(function (p, i) { return (i ? "L" : "M") + X(p) + "," + Y(ser.obs[i]); }).join("");
      el("path", { d: d, fill: "none", stroke: col, "stroke-width": 1.4, opacity: 0.5 }, s);
      ser.pred.forEach(function (p, i) {
        var c = el("circle", { cx: X(p), cy: Y(ser.obs[i]), r: 4.4,
          fill: j === 0 ? col : P.paper, stroke: col, "stroke-width": 1.8 }, s);
        hoverable(c, ser.label + "\npredicted " + fmt(p, 3) + "\nobserved  " + fmt(ser.obs[i], 3) +
          (ser.n ? "\nn = " + ser.n[i] : ""));
      });
    });
    text(s, (padL + W - padR) / 2, H - 8, spec.xlab, { anchor: "middle", size: 11 });
    text(s, 14, (padT + H - padB) / 2, spec.ylab,
      { anchor: "middle", size: 11, transform: "rotate(-90 14 " + ((padT + H - padB) / 2) + ")" });
  }

  /* =================================================================
     Split-variability strip — every fold-level estimate as a tick, with
     the pooled median and both standard errors drawn to the same scale.
     ================================================================= */
  function strip(host, spec) {
    var W = 700, padL = 46, padR = 30;
    var noteY = 16, bar1 = 48, bar2 = 80, cloudTop = 104, baseY = 140;
    var H = baseY + 50;
    var s = svg(host, W, H, spec.alt);
    var v = spec.values;
    var lo = Math.min.apply(null, v), hi = Math.max.apply(null, v);
    lo = Math.min(lo, spec.median - 1.96 * spec.se);
    hi = Math.max(hi, spec.median + 1.96 * spec.se);
    var pad = ((hi - lo) || 1) * 0.08; lo -= pad; hi += pad;
    var X = function (q) { return padL + (q - lo) / (hi - lo) * (W - padL - padR); };

    if (spec.note) text(s, padL, noteY, spec.note, { size: 10 });

    niceTicks(lo, hi, 6).forEach(function (t) {
      el("line", { x1: X(t), x2: X(t), y1: bar1 - 16, y2: baseY + 6, stroke: P.grid, "stroke-width": 1 }, s);
      text(s, X(t), baseY + 22, fmt(t, 1), { anchor: "middle", size: 10.5 });
    });
    if (lo < 0 && hi > 0) {
      el("line", { x1: X(0), x2: X(0), y1: bar1 - 16, y2: baseY + 6, stroke: P.ink,
        "stroke-width": 1, "stroke-dasharray": "2 3", opacity: 0.55 }, s);
    }
    // every fold-level estimate, jittered vertically so the density shows
    v.forEach(function (q, i) {
      var j = ((i * 37) % 23) / 23;
      var y = cloudTop + j * (baseY - cloudTop - 4);
      el("line", { x1: X(q), x2: X(q), y1: y, y2: y + 5, stroke: P.s1, "stroke-width": 1.4, opacity: 0.4 }, s);
    });
    el("line", { x1: X(spec.median), x2: X(spec.median), y1: bar1 - 16, y2: baseY + 6,
      stroke: P.s1, "stroke-width": 2 }, s);
    // the two standard errors, same scale, label sitting above each bar
    [{ se: spec.seNaive, y: bar1, label: "mean of the split SEs  \u00B11.96 \u00D7 " + fmt(spec.seNaive, 2), col: P.ghost },
     { se: spec.se, y: bar2, label: "DIRTS inflated SE  \u00B11.96 \u00D7 " + fmt(spec.se, 2), col: P.s1 }
    ].forEach(function (bd) {
      var x1 = X(spec.median - 1.96 * bd.se), x2 = X(spec.median + 1.96 * bd.se);
      text(s, x1, bd.y - 8, bd.label, { size: 10, fill: bd.col });
      el("line", { x1: x1, x2: x2, y1: bd.y, y2: bd.y, stroke: bd.col,
        "stroke-width": 2.4, "stroke-linecap": "round" }, s);
      [x1, x2].forEach(function (cx) {
        el("line", { x1: cx, x2: cx, y1: bd.y - 5, y2: bd.y + 5, stroke: bd.col, "stroke-width": 2.4 }, s);
      });
    });
    text(s, X(spec.median), H - 8, "pooled median " + fmt(spec.median, 2),
      { anchor: "middle", size: 10.5, fill: P.s1 });
  }

  /* =================================================================
     2x2 confusion matrix as a small typographic table.
     ================================================================= */
  function confusion(host, spec) {
    var W = 430, H = 236, s = svg(host, W, H, spec.alt);
    var x0 = 124, y0 = 56, cw = 112, ch = 60;
    var m = spec.m, tot = m[0][0] + m[0][1] + m[1][0] + m[1][1];
    text(s, x0 + cw, 20, spec.title, { anchor: "middle", size: 11, fill: P.ink, weight: 600 });
    text(s, x0 + cw * 0.5, 44, "predicted 0", { anchor: "middle", size: 10 });
    text(s, x0 + cw * 1.5, 44, "predicted 1", { anchor: "middle", size: 10 });
    ["actual 0", "actual 1"].forEach(function (l, i) {
      text(s, x0 - 10, y0 + ch * i + ch / 2 + 4, l, { anchor: "end", size: 10 });
    });
    for (var i = 0; i < 2; i++) for (var j = 0; j < 2; j++) {
      var v = m[i][j], diag = i === j;
      var o = 0.09 + 0.46 * (v / tot);
      var g = el("g", null, s);
      el("rect", { x: x0 + j * cw + 1, y: y0 + i * ch + 1, width: cw - 2, height: ch - 2,
        fill: diag ? P.s2 : P.s1, "fill-opacity": diag ? o * 0.65 : o,
        stroke: P.hairline, "stroke-width": 1 }, g);
      text(g, x0 + j * cw + cw / 2, y0 + i * ch + ch / 2 + 6, String(v),
        { anchor: "middle", size: 15, fill: P.ink, weight: 600 });
      hoverable(g, (diag ? "correct" : "error") + "\nactual " + i + ", predicted " + j +
        "\n" + v + " of " + tot + " (" + fmt(100 * v / tot, 1) + "%)");
    }
    if (spec.note) text(s, x0 - 10, H - 12, spec.note, { size: 10 });
  }

  /* =================================================================
     Registry: draw now, redraw when the theme changes.
     ================================================================= */
  var KINDS = { forest: forest, barsH: barsH, pairedBars: pairedBars, scatter: scatter,
    histPair: histPair, calibration: calibration, strip: strip, confusion: confusion };

  function fig(hostId, kind, spec) {
    var host = document.getElementById(hostId);
    if (!host) return;
    figures.push({ host: host, kind: kind, spec: spec });
    P = P || palette();
    KINDS[kind](host, spec);
  }

  function redrawAll() {
    P = palette();
    figures.forEach(function (f) { KINDS[f.kind](f.host, f.spec); });
  }

  function data(id) {
    var n = document.getElementById(id);
    return n ? JSON.parse(n.textContent) : null;
  }

  window.Lab = { fig: fig, redrawAll: redrawAll, data: data, fmt: fmt };

  /* ---- theme toggle, copy buttons ---------------------------------- */
  function boot() {
    P = palette();
    var btn = document.querySelector(".theme-toggle");
    if (btn) {
      btn.addEventListener("click", function () {
        var cur = document.documentElement.getAttribute("data-theme");
        var sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        var next = cur ? (cur === "dark" ? "light" : "dark") : (sysDark ? "light" : "dark");
        document.documentElement.setAttribute("data-theme", next);
        try { localStorage.setItem("theme", next); } catch (e) {}
        redrawAll();
      });
    }
    try {
      window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redrawAll);
    } catch (e) {}

    document.querySelectorAll(".codeblock .copy").forEach(function (b) {
      b.addEventListener("click", function (ev) {
        ev.preventDefault();      // the button lives in a <summary>
        ev.stopPropagation();
        var pre = b.closest(".codeblock").querySelector("pre");
        function flash(msg) {
          b.textContent = msg;
          setTimeout(function () { b.textContent = "copy"; }, 1500);
        }
        function select() {
          var r = document.createRange(); r.selectNodeContents(pre);
          var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(r);
          flash("selected");
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(pre.innerText).then(function () { flash("copied"); }, select);
        } else select();
      });
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
