# The Acre AI portal (app.acreai.com) as one container.
#
#   docker build -f deploy/Dockerfile -t acre-portal .
#   docker run -p 8300:8300 -v /srv/acre/cad_local:/data/cad_local:ro -v /srv/acre/state:/state acre-portal
#
# The county files and the statewide index are mounted read-only from the
# host (they never enter the image — they are licensed and 30 GB); the
# portal's own store and its reports live on a second, writable volume.
# Chromium is in the image for the memo PDFs.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-optional.txt ./
RUN pip install -r requirements.txt \
    && pip install duckdb==1.5.5 pyarrow==25.0.1 fastapi==0.141.1 uvicorn==0.52.4 python-multipart==0.0.32 httpx2==2.12.0

COPY . .
RUN rm -rf cad_local contacts sources && mkdir -p cad_local /state/reports /data/cad_local

# the portal reads the index and the county files here, and keeps its state there
ENV ACRE_INDEX=/data/cad_local/index \
    ACRE_PORTAL_DB=/state/portal.sqlite \
    ACRE_REPORTS=/state/reports \
    ACRE_COOKIE_SECURE=1
# the engines resolve cad_local relative to the checkout: point it at the mount
RUN rmdir cad_local && ln -s /data/cad_local cad_local

EXPOSE 8300
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8300/health', timeout=4)"
CMD ["python3", "platform/portal/app.py", "--host", "0.0.0.0", "--port", "8300"]
