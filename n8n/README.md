# Versione n8n

Gli stessi digest come workflow n8n, per chi usa già n8n. La versione consigliata
resta lo script Python nella radice del repository: è più facile da leggere,
testare e versionare.

1. Importa `cyber_digest_daily.json` e/o `cyber_digest_weekly.json` (Import from File).
2. Nel nodo del modello imposta le tue credenziali (i workflow usano AWS Bedrock:
   puoi sostituirlo con un altro nodo chat model compatibile).
3. Nei nodi Mailjet imposta credenziali, mittente e destinatari (o sostituiscili con un nodo email SMTP).
4. Nel nodo `Build System Prompt` / `Build Weekly Prompt` modifica la `watchlist`.
5. Attiva il workflow. Il daily ricorda le notizie inviate solo nelle esecuzioni programmate.
