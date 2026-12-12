# Runtime has ZERO third-party dependencies (standard library only). pytest is the only dev dependency and is pinned.
# For byte-for-byte reproducibility, replace the tag with an image digest (docker pull + `docker inspect --format '{{index .RepoDigests 0}}'`).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONHASHSEED=0 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
CMD ["make", "run"]
