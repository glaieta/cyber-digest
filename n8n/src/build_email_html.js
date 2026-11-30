// Oggetto e HTML dell'email: porting di cyber_digest/templates/digest.html.j2 e della scelta
// dell'oggetto in cyber_digest/__main__.py. Stili scritti sugli elementi e layout a tabelle,
// largo al massimo 640px: molti client email (Outlook, Gmail in inoltro) ignorano <style>.
const cfg = $('Config').first().json;
const d = $json;
const error = d.parse_error ? d.error : null;
const articles = d.articles || [];
const failed = d.failedFeeds || [];
const total = d.feedsTotal || cfg.feeds.length;
const period = d.periodLabel;
const prefix = cfg.subjectPrefix;

// --- Oggetto ---
let subject;
if (error) {
  subject = `${prefix} ${period} - ERRORE generazione digest AI (verificare manualmente)`;
} else if (d.alerts_count) {
  const n = d.alerts_count;
  subject = `${prefix} ${period} - ATTENZIONE: ${n} ${n === 1 ? 'prodotto' : 'prodotti'} a rischio`;
} else if (d.check_count) {
  const n = d.check_count;
  subject = `${prefix} ${period} - ${n} ${n === 1 ? 'segnalazione' : 'segnalazioni'} da verificare`;
} else {
  subject = `${prefix} ${period} - produzione OK`;
}

// --- Helper ---
const esc = (v) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const safeUrl = (v) => (/^https?:\/\//i.test(String(v || '')) ? esc(v) : '#'); // blocca javascript: e simili
const SEVERITY_COLORS = { Critica: '#dc2626', Alta: '#ea580c', Media: '#d97706', Bassa: '#16a34a' };
const sevColor = (s) => SEVERITY_COLORS[s] || '#6b7280';
const FONT = 'font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;';
const CARD = 'background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;';
const H2 = 'margin:0 0 14px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#64748b;font-weight:700;';
const MUTED = 'color:#64748b;font-size:12px;';
const TEXT = 'color:#334155;font-size:14px;line-height:1.55;';
const LINK = 'color:#1d4ed8;text-decoration:none;';
const MONO = 'font-family:SFMono-Regular,Consolas,Menlo,monospace;';
const chip = (labelHtml, bg, fg) => `<span style="display:inline-block;background:${bg};color:${fg};border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700;line-height:16px;white-space:nowrap;">${labelHtml}</span>`;
const section = (inner) => `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="${CARD}margin-bottom:14px;"><tr><td style="padding:20px 24px;">${inner}</td></tr></table>`;
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// --- Barra di stato ---
let tone, headline, subline;
if (error) {
  tone = { bg: '#fef2f2', bar: '#dc2626', fg: '#991b1b', icon: '&#x26D4;' };
  headline = 'Digest non generato';
  subline = 'Lo stato dei prodotti NON è stato verificato.' + (cfg.mode === 'daily' ? ' Le notizie verranno riproposte nel prossimo digest.' : '');
} else if (d.alerts_count) {
  tone = { bg: '#fef2f2', bar: '#dc2626', fg: '#991b1b', icon: '&#x26A0;&#xFE0F;' };
  headline = plural(d.alerts_count, 'prodotto a rischio', 'prodotti a rischio');
  subline = 'Vulnerabilità con CVE confermate dagli articoli: valutare la patch.';
} else if (d.check_count) {
  tone = { bg: '#fffbeb', bar: '#d97706', fg: '#92400e', icon: '&#x1F50D;' };
  headline = plural(d.check_count, 'segnalazione da verificare', 'segnalazioni da verificare');
  subline = 'Nessuna vulnerabilità confermata, ma qualcosa merita un controllo manuale.';
} else {
  tone = { bg: '#f0fdf4', bar: '#16a34a', fg: '#166534', icon: '&#x2705;' };
  headline = 'Produzione OK';
  subline = 'Nessuna vulnerabilità confermata sui prodotti monitorati.';
}

const cves = d.cves || [];
const news = [...(d.top_news || [])].sort((a, b) => Number(!!b.production_impact) - Number(!!a.production_impact));
const preheader = error
  ? 'Digest AI non generato: verificare manualmente.'
  : `${headline} · ${cves.length} CVE · ${news.length} notizie · ${articles.length} articoli analizzati`;

const rows = [];

// Intestazione e stato
rows.push(`<tr><td style="background:#0f172a;border-radius:12px 12px 0 0;padding:26px 28px 22px;">
  <div style="color:#94a3b8;font-size:11px;letter-spacing:.14em;text-transform:uppercase;font-weight:700;">&#x1F6E1;&#xFE0F; ${esc(cfg.title)}</div>
  <div style="color:#ffffff;font-size:24px;font-weight:700;margin-top:6px;">${esc(period)}</div>
  <div style="color:#cbd5e1;font-size:13px;margin-top:4px;">${articles.length} articoli analizzati &middot; ${total - failed.length}/${total} fonti raggiungibili</div>
</td></tr>`);
rows.push(`<tr><td style="background:${tone.bg};border-left:6px solid ${tone.bar};padding:18px 24px;">
  <div style="color:${tone.fg};font-size:19px;font-weight:700;">${tone.icon} ${esc(headline)}</div>
  <div style="color:${tone.fg};font-size:13px;margin-top:3px;opacity:.9;">${esc(subline)}</div>
</td></tr>`);

if (!error) {
  const kpis = [
    [d.alerts_count, 'a rischio', d.alerts_count ? '#dc2626' : '#94a3b8'],
    [d.check_count, 'da verificare', d.check_count ? '#d97706' : '#94a3b8'],
    [cves.length, 'CVE', '#0f172a'],
    [news.length, 'notizie', '#0f172a'],
  ].map(([value, label, color]) => `<td align="center" width="25%" style="padding:12px 4px;">
      <div style="font-size:26px;font-weight:800;color:${color};line-height:1;">${value}</div>
      <div style="${MUTED}margin-top:5px;text-transform:uppercase;letter-spacing:.05em;font-size:10px;font-weight:700;">${label}</div>
    </td>`).join('');
  rows.push(`<tr><td style="background:#ffffff;padding:6px 12px;border-bottom:1px solid #e2e8f0;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>${kpis}</tr></table></td></tr>`);
}
if (failed.length) {
  rows.push(`<tr><td style="background:#fffbeb;padding:10px 24px;color:#92400e;font-size:12px;border-bottom:1px solid #fde68a;">Fonti non raggiungibili (${failed.length}/${total}): ${esc(failed.join(', '))}</td></tr>`);
}

// Sezioni
const body = [];
if (error) {
  body.push(section(`<div style="${H2}">Dettaglio errore</div>
  <div style="${TEXT}">${esc(error)}</div>
  ${d.error_raw ? `<pre style="white-space:pre-wrap;font-size:11px;background:#f1f5f9;padding:10px;border-radius:6px;color:#334155;${MONO}">${esc(d.error_raw)}</pre>` : ''}`));
  const list = articles.slice(0, 80).map((a) => `<div style="font-size:13px;line-height:1.5;margin-bottom:6px;"><span style="${MUTED}">${esc(a.source)}</span> &middot; <a href="${safeUrl(a.link)}" style="${LINK}">${esc(a.title)}</a></div>`).join('');
  body.push(section(`<div style="${H2}">&#x1F4F0; Articoli raccolti (${articles.length})</div>${list || `<div style="${MUTED}font-style:italic;">Nessun articolo.</div>`}`));
} else {
  if (d.executive_summary) {
    body.push(section(`<div style="${H2}">&#x1F4CB; Executive summary</div><div style="${TEXT}font-size:15px;line-height:1.65;">${esc(d.executive_summary)}</div>`));
  }

  // Prodotti: in evidenza solo quelli da guardare, gli altri in una riga compatta
  const status = d.production_status || [];
  const flagged = status.filter((p) => p.status !== 'safe');
  const safe = status.filter((p) => p.status === 'safe');
  let products = `<div style="${H2}">&#x1F3ED; Prodotti in produzione</div>`;
  for (const p of flagged) {
    const risk = p.status === 'at_risk';
    products += `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:10px;background:${risk ? '#fef2f2' : '#fffbeb'};border-left:4px solid ${risk ? '#dc2626' : '#d97706'};border-radius:6px;"><tr><td style="padding:12px 16px;">
    <div style="font-size:15px;font-weight:700;color:#0f172a;">${esc(p.product)} ${risk ? chip('A RISCHIO', '#dc2626', '#ffffff') : chip('DA VERIFICARE', '#d97706', '#ffffff')}</div>
    ${p.note ? `<div style="${TEXT}font-size:13px;margin-top:5px;">${esc(p.note)}</div>` : ''}
    ${(p.cve_ids || []).length ? `<div style="margin-top:7px;">${p.cve_ids.map((cid) => `<span style="display:inline-block;${MONO}font-size:12px;background:#ffffff;border:1px solid #e2e8f0;border-radius:4px;padding:1px 6px;margin:0 4px 4px 0;color:#0f172a;">${esc(cid)}</span>`).join('')}</div>` : ''}
    ${risk ? '' : `<div style="${MUTED}margin-top:6px;font-style:italic;">Perché da verificare: ${esc(p.check_reason)}</div>`}
    ${p.source_url ? `<div style="margin-top:6px;font-size:12px;"><a href="${safeUrl(p.source_url)}" style="${LINK}">Fonte &rarr;</a></div>` : ''}
  </td></tr></table>`;
  }
  if (safe.length) {
    products += `<div style="${MUTED}margin:${flagged.length ? '6px' : '0'} 0 8px;">&#x2705; Nessuna segnalazione (${safe.length}):</div>
  <div style="line-height:26px;">${safe.map((p) => chip(esc(p.product), '#f0fdf4', '#166534')).join(' ')}</div>`;
  }
  body.push(section(products));

  // CVE
  let cveHtml = `<div style="${H2}">&#x1F6A8; CVE (${cves.length})</div>`;
  cves.forEach((c, i) => {
    const pad = i === 0 ? '0' : '14px';
    const color = sevColor(c.severity);
    cveHtml += `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="${i < cves.length - 1 ? 'border-bottom:1px solid #f1f5f9;' : ''}"><tr>
    <td width="78" valign="top" style="padding:${pad} 0 14px;">
      <div style="background:${color};color:#ffffff;border-radius:6px;text-align:center;padding:6px 4px;">
        <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;">${esc(c.severity || 'N/D')}</div>
        ${c.nvd_score != null ? `<div style="font-size:17px;font-weight:800;line-height:1.1;">${esc(c.nvd_score)}</div>` : ''}
      </div>
    </td>
    <td valign="top" style="padding:${pad} 0 14px 14px;">
      <div><span style="${MONO}font-weight:700;font-size:14px;color:#0f172a;">${esc(c.id)}</span>
        ${c.nvd_kev ? chip('SFRUTTATA · KEV CISA', '#7f1d1d', '#ffffff') : ''}
        ${c.production_impact ? chip('&#x26A0;&#xFE0F; ' + esc((c.impacted_products || []).join(', ')), '#fee2e2', '#991b1b') : ''}
        ${!c.in_sources ? chip('ID DA VERIFICARE', '#e2e8f0', '#334155') : ''}</div>
      ${c.affected ? `<div style="${MUTED}margin-top:3px;font-weight:600;">${esc(c.affected)}</div>` : ''}
      <div style="${TEXT}font-size:13px;margin-top:4px;">${esc(c.description || c.nvd_description)}</div>
      ${c.valid_id ? `<div style="margin-top:6px;font-size:12px;"><a href="https://nvd.nist.gov/vuln/detail/${esc(c.id)}" style="${LINK}">NVD &rarr;</a>&nbsp;&nbsp;&nbsp;<a href="https://www.cve.org/CVERecord?id=${esc(c.id)}" style="${LINK}">CVE.org &rarr;</a></div>` : ''}
    </td>
  </tr></table>`;
  });
  if (!cves.length) cveHtml += `<div style="${MUTED}font-style:italic;font-size:14px;">Nessuna CVE rilevante.</div>`;
  if (d.nvd_stats && d.nvd_stats.failed) cveHtml += `<div style="${MUTED}font-style:italic;margin-top:8px;">Arricchimento NVD non riuscito per ${d.nvd_stats.failed} CVE.</div>`;
  body.push(section(cveHtml));

  // Notizie
  let newsHtml = `<div style="${H2}">&#x1F4F0; Notizie principali (${news.length})</div>`;
  news.forEach((n, i) => {
    newsHtml += `<div style="padding:${i === 0 ? '0' : '14px'} 0 14px;${i < news.length - 1 ? 'border-bottom:1px solid #f1f5f9;' : ''}">
    <div style="font-size:15px;font-weight:700;line-height:1.35;"><a href="${safeUrl(n.url)}" style="color:#0f172a;text-decoration:none;">${esc(n.title)}</a></div>
    <div style="margin-top:4px;"><span style="${MUTED}font-weight:600;">${esc(n.source)}</span>
      ${n.production_impact ? '&nbsp;' + chip('&#x26A0;&#xFE0F; ' + esc((n.impacted_products || []).join(', ')), '#fee2e2', '#991b1b') : ''}</div>
    <div style="${TEXT}margin-top:6px;">${esc(n.summary)}</div>
  </div>`;
  });
  if (!news.length) newsHtml += `<div style="${MUTED}font-style:italic;font-size:14px;">Nessuna notizia rilevante.</div>`;
  body.push(section(newsHtml));

  if ((d.weekly_trends || []).length) {
    body.push(section(`<div style="${H2}">&#x1F4C8; Trend della settimana</div>` + d.weekly_trends.map((t) => `<div style="border-left:3px solid #6366f1;padding:2px 0 2px 14px;margin-bottom:14px;">
    <div style="font-size:14px;font-weight:700;color:#0f172a;">${esc(t.title)}</div>
    <div style="${TEXT}font-size:13px;margin-top:3px;">${esc(t.description)}</div>
  </div>`).join('')));
  }
}
rows.push(`<tr><td style="padding:16px 0 0;">${body.join('\n')}</td></tr>`);

// Piè di pagina
const generatedAt = new Date().toLocaleString('it-IT', {
  timeZone: cfg.timezone, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
}).replace(',', '');
rows.push(`<tr><td align="center" style="padding:8px 20px 4px;color:#94a3b8;font-size:11px;line-height:1.6;">
  Generato da cyber-digest (n8n) il ${esc(generatedAt)} &middot; modello ${esc(cfg.llm.model)}<br>
  Fonti: ${esc(cfg.feeds.map((f) => f.source).join(' · '))}
</td></tr>`);

const html = `<!DOCTYPE html>
<html lang="it"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>${esc(subject)}</title>
</head>
<body style="margin:0;padding:0;background:#eef2f7;${FONT}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">${esc(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#eef2f7;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:640px;">
${rows.join('\n')}
</table>
</td></tr>
</table>
</body></html>`;

return [{ json: { subject, html, parse_error: !!error, alerts_count: d.alerts_count || 0, check_count: d.check_count || 0, llm_usage: d.llm_usage } }];
