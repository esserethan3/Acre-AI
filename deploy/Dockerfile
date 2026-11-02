# The Acre AI portal (app.acreai.com) as one container.
#
#   docker build -f deploy/Dockerfile -t acre-portal .
#   docker run -p 8300:8300 -v /srv/acre/cad_local:/data/cad_local:ro -v /srv/acre/state:/state acre-portal
#
# The county files and the statewide index are mounted read-only from the
# host (they never enter the image — they are licensed and 30 GB); the
# portal's own store, its reports, its uploads and its per-parcel caches live on a
# second, writable volume.
# Chromium is in the image for the memo PDFs.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium fonts-dejavu-core poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-optional.txt ./
RUN pip install -r requirements.txt \
    && pip install duckdb==1.5.5 pyarrow==25.0.1 fastapi==0.141.1 uvicorn==0.52.4 python-multipart==0.0.32 httpx2==2.12.0

COPY . .
RUN rm -rf cad_local contacts sources && mkdir -p cad_local /data/cad_local \
    /state/reports /state/requests /state/docs /state/aerials /state/outlines /state/geometry /state/changes

# the portal reads the index, the county files and the tiles here (read-only), and keeps
# everything it writes there: the store, the reports, the uploads (the verification
# workflow's attachments, the data room's documents) and the per-parcel caches (aerials,
# outlines, geometry, change panels). The county mount is read-only, so none of these
# may default to cad_local/ as they do on a developer's checkout.
ENV ACRE_INDEX=/data/cad_local/index \
    ACRE_TILES=/data/cad_local/tiles \
    ACRE_PORTAL_DB=/state/portal.sqlite \
    ACRE_REPORTS=/state/reports \
    ACRE_REQUEST_FILES=/state/requests \
    ACRE_DOCS=/state/docs \
    ACRE_AERIALS=/state/aerials \
    ACRE_OUTLINES=/state/outlines \
    ACRE_GEOMETRY=/state/geometry \
    ACRE_CHANGES=/state/changes \
    ACRE_COOKIE_SECURE=1
# the engines resolve cad_local relative to the checkout: point it at the mount
RUN rmdir cad_local && ln -s /data/cad_local cad_local

EXPOSE 8300
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8300/health', timeout=4)"
CMD ["python3", "platform/portal/app.py", "--host", "0.0.0.0", "--port", "8300"]
