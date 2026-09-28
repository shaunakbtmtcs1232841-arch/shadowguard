"""Shared paths and settings used by Shadowguard modules."""

from pathlib import Path


# Resolve data files from the repository location, not the current directory.
BASE_DIR = Path(__file__).resolve().parent
INTERFACE = "eth1"
# Capture client traffic on the LAN and DNS lookups made by the gateway on NAT.
CAPTURE_INTERFACES = [INTERFACE, "eth0"]
AI_DOMAINS_FILE = BASE_DIR / "data" / "ai_domains.txt"
APPROVED_DOMAINS_FILE = BASE_DIR / "data" / "approved_domains.txt"
DB_PATH = BASE_DIR / "data" / "events.db"
