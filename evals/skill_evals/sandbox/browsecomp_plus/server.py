"""Serve the BrowseComp-Plus search tool over MCP, as the benchmark's searcher/mcp_server.py does for BM25.

Upstream starts it with `--searcher-type bm25 --index-path indexes/bm25` and the defaults k=5 and
snippet_max_tokens=512, without --get-document; this keeps those settings and only drops the ngrok tunnel and the
other searchers, which need packages the BM25 path does not.
"""

import argparse

from fastmcp import FastMCP
from searchers.bm25_searcher import BM25Searcher

from tools import register_tools

searcher = BM25Searcher(argparse.Namespace(index_path="/index"))
mcp = FastMCP(name="search-server")
register_tools(mcp, searcher, snippet_max_tokens=512, k=5, include_get_document=False)
mcp.run(transport="http", path="/mcp", host="0.0.0.0", port=8000)
