// CONFIGURAZIONE (equivale a config.yaml della versione Python): modifica qui.
// I secret NON stanno qui: la chiave del modello è nella credenziale "Header Auth"
// del nodo "Call LLM", le chiavi Mailjet nella credenziale dei nodi di invio.
return [{
  json: {
    mode: '__MODE__',                        // daily | weekly
    title: '__TITLE__',
    subjectPrefix: '[CYBER DIGEST]',
    timezone: 'Europe/Rome',

    windowHours: __WINDOW_HOURS__,
    mondayWindowHours: __MONDAY_WINDOW_HOURS__, // il lunedì copre anche il weekend (0 = come gli altri giorni)
    maxArticles: __MAX_ARTICLES__,
    maxUndated: 15,
    maxNews: __MAX_NEWS__,
    maxCves: __MAX_CVES__,
    summaryChars: __SUMMARY_CHARS__,
    dedup: __DEDUP__,                        // non riproporre notizie già inviate
    dedupDays: 7,

    // Configurazione provata: qwen3.8-27b su regolo.ai con ragionamento attivo.
    // Il ragionamento consuma lo stesso budget di maxTokens della risposta.
    llm: {
      baseUrl: 'https://api.regolo.ai/v1',
      model: 'qwen3.8-27b',
      temperature: 0.2,
      maxTokens: 24000,                       // ragionamento + risposta
      timeoutSeconds: 900,                    // per tentativo: il ragionamento è lento
      jsonMode: true,                         // false se il provider non supporta response_format
      extraBody: { reasoning_effort: 'medium' },
      priceInputPerMtok: null,                // es. 0.50: se impostati, il costo finisce nell'esecuzione
      priceOutputPerMtok: null,               // es. 3.40
      priceCurrency: 'EUR',
    },

    nvd: {
      enabled: true,
      apiKey: '',                             // facoltativa (gratuita): da 6,5 a 0,7 secondi per CVE
    },

    feeds: [
      { source: 'CSIRT Italia', url: 'https://www.acn.gov.it/portale/feedrss/-/journal/rss/20119/723192' },
      { source: 'CERT-EU Threat Intel', url: 'https://cert.europa.eu/publications/threat-intelligence-rss' },
      { source: 'CERT-EU Advisories', url: 'https://cert.europa.eu/publications/security-advisories-rss' },
      { source: 'SANS ISC', url: 'https://isc.sans.edu/rssfeed_full.xml' },
      { source: 'The Hacker News', url: 'https://feeds.feedburner.com/TheHackersNews' },
      { source: 'Bleeping Computer', url: 'https://www.bleepingcomputer.com/feed/' },
      { source: 'Krebs on Security', url: 'https://krebsonsecurity.com/feed/' },
      { source: 'UK NCSC', url: 'https://www.ncsc.gov.uk/api/1/services/v1/all-rss-feed.xml' },
    ],

    // Elenca anche i componenti sottostanti: una falla in Python riguarda Django,
    // una in runc o containerd riguarda Docker. Evita termini troppo generici
    // ("edge", "teams" da soli) che compaiono in frasi qualsiasi.
    watchlist: [
      { name: 'Nginx', keywords: ['nginx'] },
      { name: 'PostgreSQL', keywords: ['postgresql', 'postgres'] },
      { name: 'OpenSSH', keywords: ['openssh', 'ssh'] },
      { name: 'Apache HTTP Server', keywords: ['apache http server', 'httpd', 'apache2'] },
      { name: 'Django', keywords: ['django', 'python'] },
      { name: 'Docker', keywords: ['docker', 'containerd', 'runc'] },
      { name: 'GitLab', keywords: ['gitlab'] },
      { name: 'VMware ESXi', keywords: ['vmware esxi', 'esxi', 'vcenter'] },
      { name: 'Microsoft 365', keywords: ['microsoft 365', 'm365', 'office 365', 'exchange online', 'sharepoint', 'outlook'] },
      { name: 'Fortinet FortiGate', keywords: ['fortigate', 'fortios', 'fortinet'] },
      { name: 'Google Chrome', keywords: ['google chrome', 'chrome', 'chromium', 'v8'] },
      { name: 'Mozilla Firefox', keywords: ['firefox', 'mozilla firefox'] },
    ],
  },
}];
