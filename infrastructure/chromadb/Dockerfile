FROM chromadb/chroma:1.0.20

# The upstream Rust image does not guarantee an HTTP client for its healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
