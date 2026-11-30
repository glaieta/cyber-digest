# Versione n8n

Gli stessi digest come workflow n8n, per chi usa già n8n. È un porting della
versione Python nella radice del repository: stesso prompt, stessi controlli
sulla risposta del modello, stesso arricchimento NVD, stessa email. La versione
consigliata resta quella Python: è più facile da leggere, testare e versionare.

Provato con n8n 2.49.

## Installazione

1. Importa `cyber_digest_daily.json` e/o `cyber_digest_weekly.json` (Import from File).
2. Nel nodo **Config** imposta prodotti (`watchlist`), fonti, modello e limiti: è
   l'equivalente di `config.yaml`.
3. Nel nodo **Call LLM** crea una credenziale *Header Auth* con nome
   `Authorization` e valore `Bearer <chiave API del modello>`.
4. Nei nodi **Send Empty Email** e **Send Digest Email** imposta la credenziale
   Mailjet, il mittente (deve essere verificato in Mailjet) e i destinatari.
5. Attiva il workflow.

## Come funziona

```
Config → feed RSS → Select Articles → Build Prompt → Call LLM → Parse AI Response
       → Enrich CVEs with NVD → Build Email HTML → Send Digest Email → Mark Seen URLs
```

- **Call LLM** chiama direttamente `/chat/completions` di un'API compatibile
  OpenAI (di default qwen3.8-27b su regolo.ai, con i valori provati: 24000 token,
  timeout 15 minuti, `reasoning_effort: medium`). Riprova 3 volte su errori di rete.
- **Parse AI Response** applica gli stessi controlli di `cyber_digest/verify.py`
  e riporta token e costo della chiamata nel campo `llm_usage`, visibile
  nell'esecuzione (con i prezzi impostati in Config).
- Se il modello non risponde o restituisce JSON non valido arriva comunque
  un'email di errore e l'esecuzione termina con **Stop and Error**: collega un
  *Error Workflow* se vuoi una notifica.
- Il daily ricorda le notizie inviate solo nelle esecuzioni del workflow
  attivo: n8n non salva quei dati nelle esecuzioni manuali.

## Differenze rispetto alla versione Python

- Un JSON non valido non viene richiesto di nuovo al modello: si riprova solo
  su errori di rete o HTTP. Con 24000 token è raro, ma succede.
- Niente notifiche ntfy: in n8n si ottiene lo stesso con un Error Workflow.

## Modificare i workflow

I due JSON sono generati: il codice dei nodi sta in `src/`, uguale per daily e
weekly, e cambiano solo pianificazione e valori di Config. Dopo una modifica:

```bash
python n8n/build_workflows.py
```
