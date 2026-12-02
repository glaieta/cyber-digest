```text
                     ██████╗██╗   ██╗██████╗ ███████╗██████╗
      ▄▄▀▀▀▀▄▄      ██╔════╝╚██╗ ██╔╝██╔══██╗██╔════╝██╔══██╗
     █▀      ▀█     ██║      ╚████╔╝ ██████╔╝█████╗  ██████╔╝
     █        █     ██║       ╚██╔╝  ██╔══██╗██╔══╝  ██╔══██╗
     █        █     ╚██████╗   ██║   ██████╔╝███████╗██║  ██║
   ▄████████████▄    ╚═════╝   ╚═╝   ╚═════╝ ╚══════╝╚═╝  ╚═╝
   ██████▀▀██████
   █████▌  ▐█████   ██████╗ ██╗ ██████╗ ███████╗███████╗████████╗
   ██████  ██████   ██╔══██╗██║██╔════╝ ██╔════╝██╔════╝╚══██╔══╝
   ██████  ██████   ██║  ██║██║██║  ███╗█████╗  ███████╗   ██║
   ▀████████████▀   ██║  ██║██║██║   ██║██╔══╝  ╚════██║   ██║
                    ██████╔╝██║╚██████╔╝███████╗███████║   ██║
                    ╚═════╝ ╚═╝ ╚═════╝ ╚══════╝╚══════╝   ╚═╝

   feed RSS ─► LLM ─► CVE × watchlist ─► NVD / CISA KEV ─► email
   ISO/IEC 27001:2022 · A.5.7 Threat intelligence · A.8.8 Vulnerabilità
```

Ogni mattina legge i feed di sicurezza (CSIRT Italia, CERT-EU, SANS ISC, UK NCSC,
BleepingComputer, The Hacker News, Krebs…), fa riassumere le notizie a un LLM,
estrae le CVE e le **incrocia con la lista dei tuoi prodotti**. Ti arriva un'email
con tre colonne: prodotti **a rischio**, **da verificare**, **ok**.

Funziona con qualsiasi API compatibile OpenAI: un modello open weight come
Qwen3.8-27B su un cloud europeo (OVHcloud AI Endpoints, regolo.ai), un modello
locale con Ollama/vLLM, oppure AWS Bedrock.

> **Solo a titolo di esempio.** Questo repository accompagna un post su come
> coprire con poca spesa il primo passo dei controlli A.5.7 e A.8.8: restare
> informati su ciò che riguarda i propri sistemi. Non è un prodotto né un
> servizio mantenuto. Prendilo come punto di partenza da adattare e verificare
> nel tuo contesto. Non sostituisce una piattaforma di vulnerability management
> e non copre le dipendenze delle applicazioni (librerie npm, Composer, pip…).
> Viene fornito "così com'è", senza garanzie (vedi [Licenza](#licenza)).

## Perché

La ISO/IEC 27001:2022 chiede di raccogliere informazioni sulle minacce
(**A.5.7 Threat intelligence**) e di conoscere tempestivamente le vulnerabilità
dei sistemi in uso (**A.8.8 Gestione delle vulnerabilità tecniche**).
Questo script automatizza la parte noiosa: leggere, filtrare, incrociare.

> **Per l'audit:** l'email archiviata prova che l'informazione arriva. L'auditor
> però ti chiederà cosa ne hai fatto: tieni una traccia per ogni segnalazione
> (un ticket, una patch, anche un "valutato, non applicabile").

## Come funziona

```
feed RSS ──► selezione (finestra temporale, deduplica) ──► LLM ──► controlli nel codice ──► NVD ──► email / ntfy
```

**Non si fida ciecamente del modello.** Dopo la risposta dell'LLM, il codice:

1. segna come **ID DA VERIFICARE** le CVE il cui ID non compare negli articoli (possibili invenzioni);
2. rende coerente lo stato: se una CVE colpisce Python e Django, li segna entrambi;
3. conferma un prodotto "a rischio" solo se un articolo lo cita davvero (o cita un suo componente);
4. sposta in **da verificare** le segnalazioni senza CVE: disservizi, PoC generici, breach del fornitore;
5. prende CVSS e stato **KEV CISA** da NVD: la gravità ufficiale prevale sulla stima del modello.

Due modalità:

| | `daily` | `weekly` |
|---|---|---|
| Finestra | 36 ore (72 il lunedì) | 7 giorni |
| Deduplica | sì: non ripropone notizie già inviate | no: vuole tutta la settimana |
| Contenuto | notizie, CVE, stato prodotti | + executive summary e trend |

Se il modello non risponde o restituisce JSON non valido arriva comunque un'email
(con l'elenco degli articoli e l'errore) e lo script esce con codice 1. Nel daily
le notizie vengono riproposte al giro successivo.

## Avvio rapido

```bash
git clone <questo repository> && cd cyber-digest
cp config.example.yaml config.yaml   # fonti, prodotti, destinatari, modello
cp .env.example .env                 # chiave del modello e SMTP
```

**Con Docker**

```bash
docker build -t cyber-digest .
mkdir -p data && sudo chown 10001 data   # il container gira come utente non root (uid 10001)
docker run --rm --env-file .env \
  -v "$PWD/config.yaml:/config/config.yaml:ro" -v "$PWD/data:/data" \
  cyber-digest daily
```

**Con Python (3.10+)**

```bash
pip install -r requirements.txt        # requirements-bedrock.txt per AWS Bedrock
set -a && . ./.env && set +a
python -m cyber_digest daily --dry-run --output anteprima.html   # prova senza inviare
python -m cyber_digest daily
python -m cyber_digest weekly
```

Nel container la memoria delle notizie inviate è in `/data/state.json`: monta `/data` come volume.

`--dry-run` non invia email/notifiche e non aggiorna la memoria: usalo per provare
la configurazione e aprire l'anteprima nel browser.

## Configurazione

Tutto è in `config.yaml` (vedi `config.example.yaml`, commentato). I secret stanno
**solo** nelle variabili d'ambiente (`.env.example`); ognuna può essere letta anche
da file con il suffisso `_FILE` (es. `LLM_API_KEY_FILE=/run/secrets/llm`).

**La watchlist è la parte che conta.** Elenca anche i componenti sottostanti:

```yaml
watchlist:
  - name: Django
    keywords: [django, python]             # una falla di Python riguarda Django
  - name: Docker
    keywords: [docker, containerd, runc]
```

Evita termini troppo generici da soli ("edge", "teams", "cloud"): compaiono in
frasi qualsiasi ("edge devices", "security teams") e generano falsi riscontri.

**Il modello.** Esempi di `llm.base_url`:

| Provider | base_url |
|---|---|
| OVHcloud AI Endpoints | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` |
| regolo.ai | `https://api.regolo.ai/v1` |
| Ollama locale | `http://localhost:11434/v1` |

Verifica l'ID esatto del modello nel catalogo del provider. Con i modelli che
"ragionano" il blocco `<think>…</think>` viene rimosso automaticamente; se il
provider non supporta `response_format`, imposta `json_mode: false`.

**Configurazione provata: qwen3.8-27b su regolo.ai** (è quella di `config.example.yaml`):

```yaml
llm:
  base_url: https://api.regolo.ai/v1
  model: qwen3.8-27b          # ID tutto minuscolo
  max_tokens: 24000           # il massimo per questo modello su regolo
  timeout: 900                # 15 minuti per tentativo
  extra_body:
    reasoning_effort: medium  # ragionamento attivo
```

Cosa abbiamo osservato:

- **Il ragionamento consuma `max_tokens`.** Il limite vale per ragionamento e
  risposta insieme: con 12000 token un'esecuzione ha speso tutto nel ragionamento
  ed è tornata vuota. Con 24000 c'è margine.
- **È lento.** Una risposta richiede 2-5 minuti: da qui il timeout di 15 minuti
  (il default di 300 secondi è al limite).
- **`reasoning_effort`** è accettato (`low`, `medium`, `xhigh`…), ma nelle nostre
  prove non ha cambiato in modo misurabile quanto il modello ragiona. Per
  disattivare il ragionamento si usa `chat_template_kwargs: {enable_thinking: false}`
  in `extra_body`: molto più veloce, ma la qualità del digest va verificata.
- **Costo misurato:** un settimanale con 100 articoli ha usato circa 18 mila token
  in ingresso e 9 mila in uscita (5 mila di ragionamento).

## Pianificazione

Con cron (il fuso orario si imposta con `CRON_TZ`, supportato da cronie e da altre implementazioni):

```cron
CRON_TZ=Europe/Rome
30 7 * * 1-6  cd /opt/cyber-digest && docker run --rm --env-file .env -v $PWD/config.yaml:/config/config.yaml:ro -v $PWD/data:/data cyber-digest daily
30 7 * * 0    cd /opt/cyber-digest && docker run --rm --env-file .env -v $PWD/config.yaml:/config/config.yaml:ro -v $PWD/data:/data cyber-digest weekly
```

Funziona allo stesso modo con [Dagu](https://github.com/dagucloud/dagu), un
timer systemd, un CronJob Kubernetes o una pipeline programmata. Il codice di uscita
diverso da 0 segnala al pianificatore che qualcosa è andato storto.

Notifiche push opzionali con [ntfy](https://ntfy.sh): imposta `ntfy.enabled: true` e
`NTFY_URL`. Arrivano quando ci sono prodotti a rischio o quando il digest non viene generato.

## Costi

Il volume tipico è di 10-50 mila token in ingresso e 4-6 mila in uscita per esecuzione.
Con un modello open weight di taglia media su un cloud europeo resta nell'ordine di
**un euro al mese** per daily e weekly insieme; controlla i prezzi correnti del tuo
provider. NVD è gratuito (con una API key gratuita è più veloce).

Ogni esecuzione registra nel log i token effettivi (ingresso, uscita e ragionamento);
con `price_input_per_mtok` e `price_output_per_mtok` in `llm` riporta anche il costo.

## Limiti

- Il modello può sbagliare: i controlli riducono gli errori, non li eliminano.
  Le segnalazioni "da verificare" vanno guardate da una persona.
- La qualità dipende dalla watchlist: un prodotto non elencato non viene segnalato.
- Alcuni feed bloccano client automatici o cambiano indirizzo: le fonti non
  raggiungibili sono indicate in fondo al banner dell'email.

## Test

```bash
pip install pytest && python -m pytest
```

## Versione n8n

Nella cartella [`n8n/`](n8n/) ci sono gli stessi digest come workflow n8n.

## Licenza

MIT
