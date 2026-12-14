FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000 \
    BINGO_DB=/data/bingo777.db

WORKDIR /app

RUN useradd --create-home --shell /usr/sbin/nologin bingo \
    && mkdir -p /data \
    && chown bingo:bingo /data

COPY --chown=bingo:bingo bingo777 ./bingo777
COPY --chown=bingo:bingo run.py README.md ./

USER bingo

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4)"

CMD ["python3", "run.py"]
