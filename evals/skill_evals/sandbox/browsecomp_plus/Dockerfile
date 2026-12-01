# The BrowseComp-Plus BM25 search server, run beside the sandbox on its internal network (browsecomp_plus.yaml).
# It serves the benchmark's own search tool (searcher/tools.py and searchers/bm25_searcher.py of the pinned upstream
# commit, MIT licence) over MCP: top 5 hits, each snippet cut to 512 tokens of the Qwen3-0.6B tokenizer, no
# get_document, as the benchmark runs Claude models. The MCP packages are pinned to the versions of its uv.lock. The index is mounted read-only at /index when the sample starts.
FROM eclipse-temurin:21-jre AS java

FROM python:3.10-slim-bookworm
ARG UPSTREAM_COMMIT=046949032b0328319cc9a02663a759ec601d9402
COPY --from=java /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk PATH=/opt/java/openjdk/bin:$PATH HF_HOME=/hf PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
    && pip install --no-cache-dir pyserini==1.2.0 fastmcp==2.9.2 transformers==4.53.2 \
       pydantic==2.9.2 pydantic-core==2.23.4 mcp==1.9.4 starlette==0.47.1 uvicorn==0.35.0 sse-starlette==2.4.1 openai==1.97.0
RUN git clone -q https://github.com/texttron/BrowseComp-Plus.git /upstream \
    && git -C /upstream checkout -q $UPSTREAM_COMMIT \
    && mkdir -p /app/searchers \
    && cp /upstream/searcher/tools.py /app/tools.py \
    && cp /upstream/searcher/searchers/base.py /upstream/searcher/searchers/bm25_searcher.py /app/searchers/ \
    && touch /app/searchers/__init__.py \
    && cp /upstream/LICENSE /app/LICENSE \
    && rm -rf /upstream
RUN python -c "from transformers import AutoTokenizer; AutoTokenizer.from_pretrained('Qwen/Qwen3-0.6B')"
COPY server.py /app/server.py
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
WORKDIR /app
EXPOSE 8000
CMD ["python", "server.py"]
