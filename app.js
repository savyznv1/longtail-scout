// LongTail Scout dashboard — renders data/scan.json produced by agent/scout.py
const fmtUsd = (n) => {
  if (n == null) return "—";
  if (n >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
  if (n >= 1e3) return "$" + (n / 1e3).toFixed(1) + "k";
  return "$" + n.toFixed(2);
};
const fmtPrice = (n) => (n == null ? "—" : n < 0.01 ? "$" + n.toPrecision(3) : "$" + n.toFixed(4));
const pct = (n) => (n == null ? "—" : (n >= 0 ? "+" : "") + n.toFixed(1) + "%");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const BAR_LABELS = [
  ["momentum", "Momentum", 25],
  ["liquidity", "Liquidity", 25],
  ["holder_spread", "Holder spread", 20],
  ["authority_safety", "Authority safety", 15],
  ["trust_age", "Trust & age", 15],
];
const VERDICT_ICON = { Watch: "👀 Watch", Caution: "⚠️ Caution", Avoid: "⛔ Avoid" };

let TOKENS = [];

function card(t) {
  const oc = t.onchain || {};
  const bars = BAR_LABELS.map(([key, label, max]) => {
    const v = t.breakdown?.[key] ?? 0;
    return `<div class="bar"><span>${label}</span><i><b style="width:${(100 * v) / max}%"></b></i><span>${v}/${max}</span></div>`;
  }).join("");
  const tags = [
    t.source === "new_pool" ? "🆕 new pool" : "🔥 trending pool",
    t.coingecko_coin_id ? "CoinGecko listed" : "pre-listing",
    t.coingecko_trending ? "CoinGecko trending" : null,
    oc.mint_authority ? "mint active" : "mint revoked",
    oc.freeze_authority ? "freeze active" : "freeze revoked",
  ].filter(Boolean).map((x) => `<span class="tag">${esc(x)}</span>`).join("");
  const reasons = (t.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const flags = (t.risk_flags || []).map((r) => `<li>${esc(r)}</li>`).join("");
  const age = t.pool_age_hours == null ? "—"
    : t.pool_age_hours < 48 ? t.pool_age_hours.toFixed(1) + "h"
    : (t.pool_age_hours / 24).toFixed(0) + "d";
  return `<article class="card" data-verdict="${esc(t.verdict)}">
    <div class="card-head">
      <span class="rank">#${t.rank}</span>
      ${t.image_url ? `<img src="${esc(t.image_url)}" alt="" loading="lazy" onerror="this.remove()">` : ""}
      <div><h3>${esc(t.symbol || "?")}</h3><div class="name">${esc(t.name || "")}</div></div>
      <div class="score"><b>${t.score}</b><span>score / 100</span></div>
    </div>
    <div><span class="verdict ${esc(t.verdict)}">${VERDICT_ICON[t.verdict] || esc(t.verdict)}</span></div>
    <div class="tags">${tags}</div>
    <div class="nums">
      <div><span>Price</span>${fmtPrice(t.price_usd)}</div>
      <div><span>24h</span><span class="${t.price_change_h24 >= 0 ? "pos" : "neg"}">${pct(t.price_change_h24)}</span></div>
      <div><span>Pool age</span>${age}</div>
      <div><span>Liquidity</span>${fmtUsd(t.reserve_usd)}</div>
      <div><span>Volume 24h</span>${fmtUsd(t.volume_h24_usd)}</div>
      <div><span>FDV</span>${fmtUsd(t.fdv_usd)}</div>
      <div><span>Traders 24h</span>${(t.unique_traders_h24 || 0).toLocaleString()}</div>
      <div><span>Top-10 holders</span>${t.holders_top10_pct == null ? "—" : t.holders_top10_pct.toFixed(0) + "%"}</div>
      <div><span>Buys / Sells</span>${(t.buys_h24 || 0).toLocaleString()} / ${(t.sells_h24 || 0).toLocaleString()}</div>
    </div>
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

function render(filter = "all") {
  const list = TOKENS.filter((t) => filter === "all" || t.verdict === filter);
  document.getElementById("tokens").innerHTML =
    list.length ? list.map(card).join("") : `<p class="muted">No tokens with this verdict in the latest scan.</p>`;
}

async function main() {
  const res = await fetch("data/scan.json", { cache: "no-store" });
  if (!res.ok) throw new Error("scan.json " + res.status);
  const data = await res.json();
  TOKENS = data.tokens || [];
  const when = new Date(data.generated_at);
  document.getElementById("scan-meta").textContent =
    `Latest scan: ${when.toLocaleString()} · ${data.tokens_scanned} Solana tokens verified on-chain`;
  document.getElementById("generated-at").textContent =
    "Scan generated " + when.toISOString();
  const counts = { Watch: 0, Caution: 0, Avoid: 0 };
  TOKENS.forEach((t) => counts[t.verdict]++);
  document.getElementById("scan-stats").innerHTML = [
    [data.tokens_scanned, "tokens scanned"],
    [counts.Watch, "👀 watch"],
    [counts.Caution, "⚠️ caution"],
    [counts.Avoid, "⛔ avoid"],
    [TOKENS.filter((t) => !t.coingecko_coin_id).length, "pre-listing finds"],
  ].map(([n, label]) => `<div class="stat"><b>${n}</b><span>${label}</span></div>`).join("");
  document.getElementById("methodology").textContent = data.methodology || "";
  document.getElementById("endpoints").innerHTML =
    (data.endpoints_used || []).map((e) => `<li>${esc(e)}</li>`).join("");
  render();
  document.querySelectorAll(".filters button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filters button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      render(btn.dataset.filter);
    });
  });
}

main().catch((e) => {
  document.getElementById("tokens").innerHTML =
    `<p class="muted">Could not load scan data (${esc(e.message)}). Run <code>python3 agent/scout.py</code> first.</p>`;
});
