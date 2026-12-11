// LongTail Scout dashboard — renders data/scan.json produced by agent/scout.py
const fmtUsd = (n) => {
  if (n == null) return "—";
  if (n >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
  if (n >= 1e3) return "$" + (n / 1e3).toFixed(1) + "k";
  return "$" + n.toFixed(2);
};
const fmtPrice = (n) =>
  n == null ? "—" : n < 0.0001 ? "$" + n.toPrecision(2)
  : n < 0.01 ? "$" + n.toPrecision(3) : "$" + n.toFixed(4);
const pct = (n) => (n == null ? "—" : (n >= 0 ? "+" : "") + n.toFixed(1) + "%");
const num = (n) => (n == null ? "—" : Math.round(n).toLocaleString("en-US"));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const BAR_LABELS = [
  ["momentum", "Momentum", 25],
  ["liquidity", "Liquidity", 25],
  ["holder_spread", "Holder spread", 20],
  ["authority_safety", "Authority safety", 15],
  ["trust_age", "Trust & age", 15],
];

let TOKENS = [];
const state = { filter: "all", query: "", sort: "score" };

function scoreRing(score) {
  const r = 26, c = 2 * Math.PI * r;
  const filled = Math.max(0, Math.min(100, score)) / 100;
  return `<div class="score-ring" role="img" aria-label="Score ${score} of 100">
    <svg width="62" height="62" viewBox="0 0 62 62">
      <circle class="track" cx="31" cy="31" r="${r}" fill="none" stroke-width="5"/>
      <circle class="arc" cx="31" cy="31" r="${r}" fill="none" stroke-width="5"
        stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${(c * (1 - filled)).toFixed(1)}"/>
    </svg>
    <div class="score-num">${Math.round(score)}</div>
    <div class="score-cap">SCORE</div>
  </div>`;
}

function sparkline(points, change24) {
  if (!points || points.length < 2) return "";
  const w = 260, h = 44, pad = 2;
  const min = Math.min(...points), max = Math.max(...points);
  const span = max - min || max || 1;
  const step = (w - pad * 2) / (points.length - 1);
  const coords = points.map((p, i) =>
    `${(pad + i * step).toFixed(1)},${(h - pad - ((p - min) / span) * (h - pad * 2)).toFixed(1)}`);
  const up = points[points.length - 1] >= points[0];
  const cls = up ? "spark-up" : "spark-down";
  return `<div class="spark-wrap">
    <svg class="spark ${cls}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"
      role="img" aria-label="24 hour price sparkline">
      <polygon class="spark-area" points="${pad},${h - pad} ${coords.join(" ")} ${w - pad},${h - pad}"/>
      <polyline class="spark-line" points="${coords.join(" ")}"/>
    </svg>
    <span class="spark-cap">24h price · ${pct(change24)}</span>
  </div>`;
}

function deltaChip(t) {
  if (t.is_new) return `<span class="tag new-badge">New</span>`;
  if (t.score_delta == null || Math.abs(t.score_delta) < 0.5) return "";
  const up = t.score_delta > 0;
  return `<span class="tag delta ${up ? "good" : "bad"}" title="Score change since previous scan">${up ? "▲" : "▼"} ${Math.abs(t.score_delta).toFixed(1)}</span>`;
}

function card(t, i) {
  const oc = t.onchain || {};
  const bars = BAR_LABELS.map(([key, label, max]) => {
    const v = t.breakdown?.[key] ?? 0;
    const w = Math.max(0, Math.min(100, (100 * v) / max));
    return `<div class="bar"><span>${label}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${w.toFixed(1)}%"></span></span>
      <span class="bar-val">${Number(v).toFixed(1)}/${max}</span></div>`;
  }).join("");

  const tags = [
    { text: t.source === "new_pool" ? "New pool" : "Trending pool" },
    { text: t.coingecko_coin_id ? "CoinGecko listed" : "Pre-listing" },
    t.coingecko_trending ? { text: "CoinGecko trending" } : null,
    t.dex ? { text: t.dex } : null,
    oc.mint_authority
      ? { text: "Mint authority active", cls: "bad" }
      : { text: "Mint revoked", cls: "good" },
    oc.freeze_authority
      ? { text: "Freeze authority active", cls: "bad" }
      : { text: "Freeze revoked", cls: "good" },
  ].filter(Boolean)
    .map((x) => `<span class="tag ${x.cls || ""}">${esc(x.text)}</span>`).join("");

  const reasons = (t.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const flags = (t.risk_flags || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const age = t.pool_age_hours == null ? "—"
    : t.pool_age_hours < 48 ? t.pool_age_hours.toFixed(1) + "h"
    : Math.round(t.pool_age_hours / 24) + "d";
  const changeCls = t.price_change_h24 == null ? "" : t.price_change_h24 >= 0 ? "pos" : "neg";
  const initial = esc((t.symbol || "?").slice(0, 1).toUpperCase());

  const metrics = [
    ["Price", fmtPrice(t.price_usd), ""],
    ["24h change", pct(t.price_change_h24), changeCls],
    ["Pool age", age, ""],
    ["Liquidity", fmtUsd(t.reserve_usd), ""],
    ["Volume 24h", fmtUsd(t.volume_h24_usd), ""],
    ["FDV", fmtUsd(t.fdv_usd), ""],
    ["Holders", num(t.holders_count), ""],
    ["Top-10 holders", t.holders_top10_pct == null ? "—" : t.holders_top10_pct.toFixed(0) + "%", ""],
    ["Buys / Sells", `${num(t.buys_h24)} / ${num(t.sells_h24)}`, ""],
  ].map(([label, value, cls]) =>
    `<div><span class="lbl">${label}</span><span class="val ${cls}">${value}</span></div>`).join("");

  return `<article class="card" data-verdict="${esc(t.verdict)}" style="--i:${i}">
    <div class="card-head">
      <span class="rank">#${t.rank}</span>
      ${t.image_url
        ? `<img class="token-img" src="${esc(t.image_url)}" alt="" loading="lazy"
             onerror="this.outerHTML='<span class=&quot;token-fallback&quot;>${initial}</span>'">`
        : `<span class="token-fallback">${initial}</span>`}
      <div class="card-title">
        <h3>${esc(t.symbol || "?")}</h3>
        <div class="name">${esc(t.name || "")}</div>
      </div>
      ${scoreRing(t.score)}
    </div>
    <div class="card-subrow">
      <span class="verdict ${esc(t.verdict)}">${esc(t.verdict)}</span>
      ${deltaChip(t)}
      ${tags}
    </div>
    ${sparkline(t.sparkline_24h, t.price_change_h24)}
    <div class="nums">${metrics}</div>
    <div class="bars">${bars}</div>
    ${reasons ? `<ul class="reasons">${reasons}</ul>` : ""}
    ${flags ? `<ul class="flags">${flags}</ul>` : ""}
    <div class="links">
      <a href="${esc(t.links.coingecko)}" target="_blank" rel="noopener">CoinGecko ↗</a>
      <a href="${esc(t.links.solscan_token)}" target="_blank" rel="noopener">Solscan token ↗</a>
      <a href="${esc(t.links.solscan_pool)}" target="_blank" rel="noopener">Pool ↗</a>
    </div>
  </article>`;
}

const SORTERS = {
  score: (a, b) => b.score - a.score,
  liquidity: (a, b) => (b.reserve_usd ?? 0) - (a.reserve_usd ?? 0),
  change24: (a, b) => (b.price_change_h24 ?? -Infinity) - (a.price_change_h24 ?? -Infinity),
  volume: (a, b) => (b.volume_h24_usd ?? 0) - (a.volume_h24_usd ?? 0),
  holders: (a, b) => (b.holders_count ?? 0) - (a.holders_count ?? 0),
};

function render() {
  const q = state.query.trim().toLowerCase();
  const list = TOKENS
    .filter((t) => state.filter === "all" || t.verdict === state.filter)
    .filter((t) => !q ||
      (t.symbol || "").toLowerCase().includes(q) ||
      (t.name || "").toLowerCase().includes(q))
    .sort(SORTERS[state.sort] || SORTERS.score);

  document.getElementById("tokens").innerHTML = list.length
    ? list.map(card).join("")
    : `<div class="empty-state">No tokens match the current filter.</div>`;
  document.getElementById("result-count").textContent =
    `Showing ${list.length} of ${TOKENS.length} tokens`;
}

function countUp(el, target, duration = 900) {
  const start = performance.now();
  const tick = (now) => {
    const p = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    el.textContent = Math.round(target * eased).toLocaleString("en-US");
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

async function main() {
  const res = await fetch("data/scan.json", { cache: "no-store" });
  if (!res.ok) throw new Error("scan.json " + res.status);
  const data = await res.json();
  TOKENS = data.tokens || [];

  const when = new Date(data.generated_at);
  document.getElementById("scan-meta").textContent =
    `LAST SCAN ${when.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })} · ` +
    `${data.tokens_scanned} SOLANA TOKENS VERIFIED ON-CHAIN · SOURCE: COINGECKO API + SOLANA RPC`;
  document.getElementById("generated-at").textContent =
    "Scan generated " + when.toISOString();

  const counts = { Watch: 0, Caution: 0, Avoid: 0 };
  TOKENS.forEach((t) => { if (t.verdict in counts) counts[t.verdict]++; });
  const stats = [
    [data.tokens_scanned, "Tokens scanned", ""],
    [counts.Watch, "Watch", "watch"],
    [counts.Caution, "Caution", "caution"],
    [counts.Avoid, "Avoid", "avoid"],
    [TOKENS.filter((t) => !t.coingecko_coin_id).length, "Pre-listing finds", ""],
  ];
  document.getElementById("scan-stats").innerHTML = stats
    .map(([, label, cls]) =>
      `<div class="hstat ${cls}"><b data-count>0</b><span>${label}</span></div>`).join("");
  document.querySelectorAll("[data-count]").forEach((el, i) => countUp(el, stats[i][0]));

  const b = data.briefing;
  if (b) {
    document.getElementById("briefing-summary").textContent = b.summary || "";
    document.getElementById("briefing-picks").innerHTML =
      (b.top_picks || []).map((p) => `<li>${esc(p.line)}</li>`).join("");
    document.getElementById("briefing-danger").innerHTML =
      (b.danger || []).map((p) => `<li>${esc(p.line)}</li>`).join("");
    document.getElementById("briefing").hidden = false;
  }

  document.getElementById("methodology-text").textContent = data.methodology || "";
  document.getElementById("endpoints").innerHTML =
    (data.endpoints_used || []).map((e) => `<li>${esc(e)}</li>`).join("");

  render();

  document.querySelectorAll(".filters button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filters button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.filter = btn.dataset.filter;
      render();
    });
  });
  document.getElementById("search").addEventListener("input", (e) => {
    state.query = e.target.value;
    render();
  });
  document.getElementById("sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    render();
  });
}

main().catch((e) => {
  document.getElementById("scan-meta").textContent = "Scan data unavailable";
  document.getElementById("tokens").innerHTML =
    `<div class="empty-state">Could not load scan data (${esc(e.message)}).
     Run <code>python3 agent/scout.py</code> to generate a fresh scan.</div>`;
});
