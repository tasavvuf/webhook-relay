FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8000
WORKDIR /srv/relay
COPY requirements.txt .
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home relay \
    && chown relay /srv/relay
COPY --chown=relay:relay app/ app/
USER relay
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=10s --retries=4 \
    CMD python -c "import os, urllib.request as u; u.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/health/ready', timeout=3).close()"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
