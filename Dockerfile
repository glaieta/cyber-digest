FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CYBER_DIGEST_STATE_FILE=/data/state.json \
    CYBER_DIGEST_CONFIG=/config/config.yaml
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cyber_digest ./cyber_digest

# utente non privilegiato; /data ospita lo stato (montalo come volume)
RUN useradd --create-home --uid 10001 digest && mkdir -p /data && chown digest /data
USER digest

ENTRYPOINT ["python", "-m", "cyber_digest"]
CMD ["daily"]
