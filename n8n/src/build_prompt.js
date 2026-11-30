// Prompt per il modello: stesso testo di cyber_digest/prompts.py.
// Produce il corpo della richiesta per /chat/completions (nodo "Call LLM").
const cfg = $('Config').first().json;
const sel = $json;
const { mode, maxNews, maxCves } = cfg;

const IMPACT_RULES = `REGOLE DI VALUTAZIONE DELL'IMPATTO:
- Considera impattato un prodotto anche quando la vulnerabilità colpisce il suo runtime o componente sottostante (i termini tra parentesi includono questi componenti, es. Python per Django, runc/containerd per Docker, Chromium per Chrome).
- Segna safe=false solo se un articolo cita esplicitamente il prodotto o uno dei suoi termini; non estendere notizie generiche (es. "bug nei motori SQL") a più prodotti senza un riferimento specifico.
- NON sono vulnerabilità: disservizi/outage, notizie generiche di settore, breach interni del fornitore senza una falla o un'azione richiesta ai clienti. In questi casi safe=true.
- Coerenza: se un prodotto compare in impacted_products di una CVE o di una notizia, deve avere safe=false in production_status.
- Riporta solo ID CVE presenti testualmente negli articoli; se non c'è un ID lascia cve_ids vuoto, non inventarlo.
- Per ogni prodotto con safe=false compila source_url con l'URL dell'articolo che lo cita e, nella note, il componente coinvolto e le condizioni di applicabilità (es. "solo host AMD con nested virtualization").`;

const FORMAT_RULES = 'FORMATO RISPOSTA: rispondi ESCLUSIVAMENTE con un oggetto JSON valido, senza markdown, senza backtick, senza testo prima o dopo. Nelle stringhe non usare doppi apici non escapati né a capo letterali.';

const productList = cfg.watchlist.map(p => {
  const kw = (p.keywords || []).join(', ');
  return `- ${p.name}` + (kw ? ` (termini e componenti: ${kw})` : '');
}).join('\n');

const schema = {};
if (mode === 'weekly') schema.executive_summary = '<5-6 righe>';
schema.top_news = [{
  rank: 1, title: '<titolo>', source: '<fonte>', url: "<url dell'articolo>", summary: '<riassunto>',
  production_impact: false, impacted_products: [],
}];
schema.cves = [{
  id: 'CVE-XXXX-XXXXX', affected: '<software/sistema>', severity: 'Critica|Alta|Media|Bassa',
  description: '<descrizione breve, massimo 2 righe>', production_impact: false, impacted_products: [],
}];
if (mode === 'weekly') schema.weekly_trends = [{ title: '<trend>', description: '<2-3 righe>' }];
schema.production_status = [{ product: '<nome esatto dalla lista>', safe: true, cve_ids: [], note: '', source_url: '' }];

let intro, tasks;
if (mode === 'weekly') {
  intro = `Sei un analista di cybersecurity senior. Hai ${sel.count} articoli della settimana (${sel.periodLabel}). Produci un DIGEST SETTIMANALE in italiano.`;
  tasks = `COMPITI:
1. executive_summary: panoramica della settimana (5-6 righe): gravità complessiva, campagne e trend rilevanti.
2. top_news: le ${maxNews} notizie più significative, riassunto di 3-4 righe ciascuna, ordinate per impatto.
3. cves: solo CVE di gravità Critica o Alta citate negli articoli, MASSIMO ${maxCves}. Priorità a quelle che impattano i prodotti in produzione e a quelle sfruttate attivamente.
4. weekly_trends: 3-5 trend (tipologie di attacco, settori colpiti, famiglie di malware).
5. production_status: valuta OGNI prodotto della lista.`;
} else {
  intro = `Sei un analista di cybersecurity senior. Hai ${sel.count} articoli pubblicati nelle ultime ore (oggi: ${sel.periodLabel}). Produci un DIGEST GIORNALIERO in italiano.`;
  tasks = `COMPITI:
1. top_news: fino a ${maxNews} notizie più rilevanti, riassunto di 2-3 righe ciascuna, ordinate per urgenza.
2. cves: le CVE citate negli articoli, MASSIMO ${maxCves}. Priorità: (a) impatto sui prodotti in produzione, (b) sfruttate attivamente o in KEV CISA, (c) Critiche e Alte.
3. production_status: valuta OGNI prodotto della lista.`;
}

const prompt = `${intro}

${tasks}

PRODOTTI IN PRODUZIONE DA MONITORARE:
${productList}

${IMPACT_RULES}

VINCOLI DI LUNGHEZZA: resta sotto ~6000 token. production_status: note di massimo 1 riga; se safe=true lascia note, cve_ids e source_url vuoti.

${FORMAT_RULES}
Struttura:
${JSON.stringify(schema, null, 2)}

ARTICOLI:
${sel.articlesText}`;

const llm = cfg.llm;
const requestBody = {
  model: llm.model,
  messages: [{ role: 'user', content: prompt }],
  temperature: llm.temperature,
  max_tokens: llm.maxTokens,
  ...(llm.jsonMode ? { response_format: { type: 'json_object' } } : {}),
  ...(llm.extraBody || {}),
};

return [{ json: { requestBody, promptChars: prompt.length } }];
