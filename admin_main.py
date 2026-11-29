"""
DNS Brute Genius Admin - launcher.

Selects which build serves traffic via the BUILD env var:
  BUILD=B  hardened v1.1 (default)
  BUILD=A  unhardened v1.0 baseline, kept for A/B comparison only

Built on Brute Genius, 5-Senses and coding-agent by Lewis James Seals Jr
(GitHub: ljrseals-dev). CREDIT NOTICE: this attribution must be retained.
"""

from __future__ import annotations

import importlib
import os

BUILD = os.getenv("BUILD", "B").strip().upper()
if BUILD not in {"A", "B"}:
    raise RuntimeError("BUILD must be 'A' or 'B'")

app = importlib.import_module(f"builds.build_{BUILD.lower()}.app").app

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "admin_main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8080")),
        reload=False,
        log_level="info",
    )
