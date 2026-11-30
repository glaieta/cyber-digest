// Marca come "visti" gli URL solo dopo l'invio riuscito dell'email e se il digest AI è valido:
// in caso di errore le notizie vengono riproposte al giro successivo.
// NB: n8n salva questi dati solo nelle esecuzioni del workflow attivo, non in quelle manuali.
const cfg = $('Config').first().json;
const parsed = $('Parse AI Response').first().json;
if (!cfg.dedup) return [{ json: { marked: 0, reason: 'deduplica disattivata' } }];
if (parsed.parse_error) return [{ json: { marked: 0, reason: 'digest non generato: URL non marcati' } }];
const urls = $('Select Articles').first().json.newUrls || [];
const staticData = $getWorkflowStaticData('global');
if (!staticData.seenUrls) staticData.seenUrls = {};
const now = Date.now();
for (const u of urls) staticData.seenUrls[u] = now;
return [{ json: { marked: urls.length, totalSeen: Object.keys(staticData.seenUrls).length } }];
