FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN addgroup --system saans && adduser --system --ingroup saans saans

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN chown -R saans:saans /app

# Cloud Run / Render inject $PORT
ENV PORT=8080 TRUST_PROXY=1
USER saans

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8080\")}/api/health', timeout=4)"

CMD exec gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 8 --timeout 60 wsgi:app
