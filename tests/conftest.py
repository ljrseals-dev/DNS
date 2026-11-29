import os
import sys

# Must be set before any build module is imported (Build B refuses to start without a token).
os.environ.setdefault("ADMIN_TOKEN", "t")
os.environ.setdefault("DNS_API_BASE_URL", "http://x")
os.environ.setdefault("DNS_API_TOKEN", "t")
os.environ.setdefault("BRUTE_GENIUS_URL", "http://127.0.0.1:8000")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
