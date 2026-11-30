// Risposta del modello -> digest verificato. Porting di cyber_digest/llm.py (extract_json)
// e di cyber_digest/verify.py (postprocess): il codice non si fida del giudizio del modello.
//   1. CVE: deduplica e segna quelle il cui ID non compare negli articoli.
//   2. Coerenza: un prodotto citato come impattato da CVE o notizie diventa "a rischio".
//   3. Conferma: "a rischio" solo se un articolo cita davvero il prodotto (o un suo componente).
//   4. Senza CVE (outage, PoC generici, breach del fornitore) -> "da verificare".
const cfg = $('Config').first().json;
const sel = $('Select Articles').first().json;
const articles = sel.articles || [];
const res = $json;

// --- Token consumati e costo (dati restituiti dal provider) ---
let llmUsage = null;
if (res.usage) {
  const u = res.usage;
  llmUsage = {
    input: Number(u.prompt_tokens) || 0,
    output: Number(u.completion_tokens) || 0,
    reasoning: Number((u.completion_tokens_details || {}).reasoning_tokens) || 0,
  };
  const { priceInputPerMtok: pin, priceOutputPerMtok: pout, priceCurrency } = cfg.llm;
  if (pin != null && pout != null) {
    llmUsage.cost = Math.round((llmUsage.input * pin + llmUsage.output * pout) / 1e6 * 1e4) / 1e4;
    llmUsage.currency = priceCurrency;
  }
}

const base = {
  periodLabel: sel.periodLabel, articles, failedFeeds: sel.failedFeeds || [], feedsTotal: sel.feedsTotal,
  llm_usage: llmUsage,
};
const fail = (reason, raw = '') => [{
  json: { ...base, parse_error: true, error: reason, error_raw: String(raw || '').slice(-800) },
}];

// --- Estrazione del JSON (tollera <think>, backtick e testo extra) ---
if (res.error) {
  const detail = typeof res.error === 'string' ? res.error : (res.error.message || JSON.stringify(res.error));
  return fail(`Errore di chiamata al modello: ${detail}`);
}
const choice = (res.choices || [])[0] || {};
const text = (choice.message || {}).content || '';
const truncated = choice.finish_reason === 'length' ? `, troncata al limite di ${cfg.llm.maxTokens} token` : '';
let cleaned = text.replace(/<think>[\s\S]*?<\/think>/gi, '');
const openThink = cleaned.toLowerCase().indexOf('<think>'); // ragionamento non chiuso
if (openThink !== -1) cleaned = cleaned.slice(0, openThink);
cleaned = cleaned.replace(/```(?:json)?/gi, '').trim();
const start = cleaned.indexOf('{');
const end = cleaned.lastIndexOf('}');
if (start === -1 || end <= start) {
  return fail(`Nessun oggetto JSON nella risposta (${text.length} caratteri${truncated || ', probabile troncamento'})`, text);
}
let digest;
try {
  digest = JSON.parse(cleaned.slice(start, end + 1));
} catch (e) {
  return fail(`JSON non valido: ${e.message} (${text.length} caratteri${truncated || ', probabile troncamento'})`, text);
}
if (!digest || typeof digest !== 'object' || Array.isArray(digest)) {
  return fail('La risposta JSON non è un oggetto', text);
}

// --- Controlli deterministici ---
const norm = (v) => String(v ?? '').trim().toLowerCase();
const asList = (v) => (Array.isArray(v) ? v : []);
const isObj = (v) => v && typeof v === 'object' && !Array.isArray(v);
const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const artText = (a) => `${a.title} ${a.summary}`;
const mentions = (txt, product) => [product.name, ...(product.keywords || [])].some((term) => {
  const t = norm(term);
  return t && new RegExp(`(^|[^a-z0-9])${escRe(t)}([^a-z0-9]|$)`, 'i').test(txt);
});
// prima corrispondenza esatta del nome normalizzato, poi per sottostringa
const findByName = (map, name) => {
  const key = norm(name);
  if (map.has(key)) return map.get(key);
  for (const [k, v] of map) if (key && (key.includes(k) || k.includes(key))) return v;
  return null;
};

digest.top_news = asList(digest.top_news).filter(isObj);
for (const n of digest.top_news) {
  n.production_impact = n.production_impact === true;
  n.impacted_products = asList(n.impacted_products);
}
digest.weekly_trends = asList(digest.weekly_trends).filter(isObj);

// 1) CVE: normalizzazione, deduplica, presenza nelle fonti
const sourceText = articles.map(artText).join(' ').toUpperCase();
const cves = [];
const seenIds = new Set();
for (const cve of asList(digest.cves)) {
  if (!isObj(cve) || !cve.id) continue;
  const id = String(cve.id).trim().toUpperCase();
  if (seenIds.has(id)) continue;
  seenIds.add(id);
  cve.id = id;
  cve.valid_id = /^CVE-\d{4}-\d{4,}$/.test(id);
  cve.in_sources = sourceText.includes(id);
  cve.impacted_products = asList(cve.impacted_products);
  cve.production_impact = cve.production_impact === true;
  cves.push(cve);
}
digest.cves = cves;

// production_status: un elemento per ogni prodotto della watchlist, con il nome della watchlist
const byName = new Map();
for (const item of asList(digest.production_status)) {
  if (isObj(item) && item.product) byName.set(norm(item.product), item);
}
const status = cfg.watchlist.map((product) => {
  const item = findByName(byName, product.name) || {};
  return {
    product: product.name,
    safe: item.safe !== false,
    cve_ids: asList(item.cve_ids).filter(Boolean).map((x) => String(x).trim().toUpperCase()),
    note: String(item.note || ''),
    source_url: String(item.source_url || ''),
    auto_flagged: false,
  };
});
const statusByName = new Map(status.map((s) => [norm(s.product), s]));

// 2) Coerenza con CVE e notizie
const flag = (names, cveId, note, url) => {
  for (const name of names || []) {
    const s = findByName(statusByName, name);
    if (!s) continue;
    if (s.safe) {
      s.safe = false;
      s.note = note;
      s.auto_flagged = true;
    }
    if (cveId && !s.cve_ids.includes(cveId)) s.cve_ids.push(cveId);
    if (url && !s.source_url) s.source_url = String(url);
  }
};
for (const cve of cves) {
  if (cve.production_impact) {
    const note = `${cve.affected ?? ''}: ${cve.description ?? ''}`.replace(/^[: ]+|[: ]+$/g, '').slice(0, 180);
    flag(cve.impacted_products, cve.id, note, null);
  }
}
for (const n of digest.top_news) {
  if (n.production_impact) flag(n.impacted_products, null, String(n.title ?? '').slice(0, 180), n.url);
}

// 3) e 4) Conferma sugli articoli e classificazione finale
const OUTAGE_RE = /outage|disservizi|interruzion|downtime|non disponibil/i;
const byUrl = new Map(articles.map((a) => [a.link, a]));
const products = new Map(cfg.watchlist.map((p) => [norm(p.name), p]));
for (const s of status) {
  if (s.safe) { s.status = 'safe'; continue; }
  const product = products.get(norm(s.product));
  const art = byUrl.get(s.source_url);
  let confirmed = !!(art && mentions(artText(art), product));
  if (!confirmed && s.cve_ids.length) {
    confirmed = articles.some((a) => mentions(artText(a), product)
      && s.cve_ids.some((cid) => artText(a).toUpperCase().includes(cid)));
  }
  if (!confirmed) {
    s.status = 'check'; s.check_reason = 'nessun articolo conferma il coinvolgimento del prodotto';
  } else if (!s.cve_ids.length && OUTAGE_RE.test(s.note)) {
    s.status = 'check'; s.check_reason = 'disservizio, non una vulnerabilità';
  } else if (!s.cve_ids.length) {
    s.status = 'check'; s.check_reason = 'nessuna CVE associata, valutare manualmente';
  } else {
    s.status = 'at_risk';
  }
}
const order = { at_risk: 0, check: 1, safe: 2 };
status.sort((a, b) => order[a.status] - order[b.status]);

return [{
  json: {
    ...digest,
    ...base, // dopo il digest: il modello non può sovrascrivere articoli e fonti
    parse_error: false,
    production_status: status,
    alerts_count: status.filter((s) => s.status === 'at_risk').length,
    check_count: status.filter((s) => s.status === 'check').length,
  },
}];
