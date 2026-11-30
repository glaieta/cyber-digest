// CVE arricchite con i dati ufficiali NVD (CVSS, descrizione, KEV CISA), poi ordinate.
// Porting di cyber_digest/nvd.py e di verify.sort_cves: la gravità NVD prevale sulla stima del modello.
const cfg = $('Config').first().json;
const digest = $json;
if (digest.parse_error) return [{ json: digest }];

const cves = digest.cves || [];
const sevFromScore = (s) => (s >= 9 ? 'Critica' : s >= 7 ? 'Alta' : s >= 4 ? 'Media' : 'Bassa');
let stats = null;

if (cfg.nvd.enabled && cves.length) {
  stats = { ok: 0, not_found: 0, failed: 0 };
  const apiKey = cfg.nvd.apiKey;
  const delayMs = apiKey ? 700 : 6500; // senza chiave NVD consente ~5 richieste ogni 30 secondi
  const headers = { 'User-Agent': 'Mozilla/5.0 (compatible; n8n-cyber-digest/1.1)' };
  if (apiKey) headers.apiKey = apiKey;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let first = true;
  let consecutiveFailures = 0;

  for (const cve of cves) {
    if (!cve.valid_id) continue;
    if (consecutiveFailures >= 3) { stats.failed++; continue; } // NVD irraggiungibile: inutile insistere
    if (!first) await sleep(delayMs);
    first = false;
    let vulns;
    try {
      const data = await this.helpers.httpRequest({
        url: `https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=${encodeURIComponent(cve.id)}`,
        headers, json: true, timeout: 20000,
      });
      vulns = (data && data.vulnerabilities) || [];
    } catch (e) {
      stats.failed++;
      consecutiveFailures++;
      continue;
    }
    consecutiveFailures = 0;
    if (!vulns.length) { cve.nvd_found = false; stats.not_found++; continue; }
    const data = vulns[0].cve || {};
    const m = data.metrics || {};
    const metric = ['cvssMetricV40', 'cvssMetricV31', 'cvssMetricV30', 'cvssMetricV2']
      .map((k) => (m[k] || [])[0]).find(Boolean);
    const cvss = metric && metric.cvssData;
    cve.nvd_found = true;
    cve.nvd_kev = !!data.cisaExploitAdd;
    cve.nvd_description = ((data.descriptions || []).find((d) => d.lang === 'en') || {}).value || '';
    if (cvss && cvss.baseScore != null) {
      cve.nvd_score = Number(cvss.baseScore);
      cve.nvd_vector = cvss.vectorString;
      cve.severity = sevFromScore(cve.nvd_score);
    }
    stats.ok++;
  }
}

// Ordine: impatto sui prodotti, KEV CISA, punteggio CVSS, gravità, ID non verificati in fondo
const SEV = { Critica: 0, Alta: 1, Media: 2, Bassa: 3 };
const key = (c) => [!c.production_impact, !c.nvd_kev, -(c.nvd_score || 0), SEV[c.severity] ?? 9, !c.in_sources].map(Number);
const sorted = [...cves].sort((a, b) => {
  const ka = key(a), kb = key(b);
  for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i]) return ka[i] - kb[i];
  return 0;
});

return [{ json: { ...digest, cves: sorted, nvd_stats: stats } }];
