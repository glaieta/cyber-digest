// Selezione degli articoli: finestra temporale, deduplica (se attiva) e limiti di volume.
// Gli URL NON vengono marcati come "visti" qui ma in "Mark Seen URLs", dopo l'invio riuscito.
const cfg = $('Config').first().json;
const now = Date.now();
const hourMs = 60 * 60 * 1000;
const dayMs = 24 * hourMs;

const weekday = new Date().toLocaleDateString('en-US', { timeZone: cfg.timezone, weekday: 'short' });
const hours = weekday === 'Mon' && cfg.mondayWindowHours ? cfg.mondayWindowHours : cfg.windowHours;
const oldest = now - hours * hourMs;

let seenUrls = {};
if (cfg.dedup) {
  const staticData = $getWorkflowStaticData('global');
  if (!staticData.seenUrls) staticData.seenUrls = {};
  for (const [url, ts] of Object.entries(staticData.seenUrls)) {
    if (now - ts > cfg.dedupDays * dayMs) delete staticData.seenUrls[url];
  }
  seenUrls = staticData.seenUrls;
}

// Fonti non raggiungibili (per il banner e per l'errore "nessuna fonte")
const feeds = $('Split Feeds').all();
const responses = $('Fetch RSS Feed').all();
const failedFeeds = feeds
  .filter((f, i) => {
    const r = responses[i] ? responses[i].json : null;
    return !r || r.error || !(r.data || r.body);
  })
  .map(f => f.json.source);

// Periodo mostrato nell'oggetto e nell'intestazione
const fmt = (d) => d.toLocaleDateString('it-IT', { timeZone: cfg.timezone, day: '2-digit', month: '2-digit', year: 'numeric' });
const periodLabel = cfg.mode === 'weekly' ? `${fmt(new Date(now - 7 * dayMs))} - ${fmt(new Date(now))}` : fmt(new Date(now));

const used = new Set();
const dated = [];
const undated = [];
for (const item of $json.all_articles || []) {
  if (!item || item._parse_empty) continue;
  const url = item.link || '';
  if (!url || used.has(url) || seenUrls[url]) continue;
  used.add(url);
  const art = {
    title: item.title || 'No title',
    link: url,
    summary: item.summary || '',
    pubDate: item.pubDate || null,
    source: item.source || 'unknown',
  };
  if (!item.pubDate) {
    if (undated.length < cfg.maxUndated) undated.push(art);
    continue;
  }
  const ts = new Date(item.pubDate).getTime();
  if (isNaN(ts) || ts < oldest || ts > now + dayMs) continue; // tollera fusi orari sbagliati nei feed
  art._ts = ts;
  dated.push(art);
}
dated.sort((a, b) => b._ts - a._ts);
const articles = [...dated, ...undated].slice(0, cfg.maxArticles).map(({ _ts, ...a }) => a);

const articlesText = articles.map((a, i) => {
  const date = a.pubDate ? new Date(a.pubDate).toISOString() : 'n/d';
  return `[${i + 1}] TITOLO: ${a.title}\nFONTE: ${a.source}\nDATA: ${date}\nRIASSUNTO: ${a.summary}\nURL: ${a.link}`;
}).join('\n\n---\n\n');

return [{
  json: {
    _empty: articles.length === 0,
    allFailed: feeds.length > 0 && failedFeeds.length === feeds.length,
    periodLabel,
    articles,
    articlesText,
    count: articles.length,
    newUrls: articles.map(a => a.link),
    failedFeeds,
    feedsTotal: feeds.length,
  },
}];
