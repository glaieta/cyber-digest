// L'HTTP Request sostituisce il JSON in ingresso: recuperiamo la fonte per indice dal nodo Split Feeds
const feeds = $('Split Feeds').all();
const results = [];

const decode = (s) => (s || '')
  .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"')
  .replace(/&#39;|&apos;/g, "'").replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&');

const MAX_SUMMARY = $('Config').first().json.summaryChars || 600;

const clean = (s, max = MAX_SUMMARY) => decode(
  (s || '').replace(/<!\[CDATA\[|\]\]>/g, '').replace(/<[^>]+>/g, ' ')
).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().substring(0, max);

$input.all().forEach((item, i) => {
  const xml = item.json.data || item.json.body || '';
  const sourceName = (feeds[i] && feeds[i].json.source) || 'unknown';
  if (!xml || typeof xml !== 'string' || item.json.error) return;

  // Atom solo se c'è un vero tag <feed> (non <feedburner:...>) e non c'è <rss>
  const isAtom = /<feed[\s>]/i.test(xml) && !/<rss[\s>]/i.test(xml);
  const entryTag = isAtom ? 'entry' : 'item';
  const regex = new RegExp(`<${entryTag}[\\s>][\\s\\S]*?<\\/${entryTag}>`, 'gi');
  const blocks = xml.match(regex) || [];

  for (const block of blocks) {
    const get = (tag) => {
      const m = block.match(new RegExp(`<${tag}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${tag}>`, 'i'));
      return m ? m[1].trim() : '';
    };

    const getLink = () => {
      const txt = clean(get('link'), 1000);
      if (txt && /^https?:\/\//i.test(txt)) return txt;
      const tags = block.match(/<link\b[^>]*>/gi) || [];
      let fallback = '';
      for (const t of tags) {
        const href = (t.match(/href="([^"]+)"/i) || [])[1];
        if (!href) continue;
        const rel = (t.match(/rel="([^"]+)"/i) || [])[1];
        if (!rel || rel === 'alternate') return decode(href.trim());
        if (!fallback) fallback = decode(href.trim());
      }
      return fallback;
    };

    const dateM = block.match(/<(pubDate|published|updated|dc:date)(?:\s[^>]*)?>([^<]+)</i);

    const title = clean(get('title'), 300);
    const link = getLink();
    if (!title && !link) continue;

    results.push({
      json: {
        title,
        link,
        summary: clean(get('description') || get('summary') || get('content:encoded') || get('content')),
        pubDate: dateM ? dateM[2].trim() : null,
        source: sourceName
      }
    });
  }
});

if (results.length === 0) return [{ json: { _parse_empty: true } }];
return results;
