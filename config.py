"""Shared paths and settings used by Shadowguard modules."""

from pathlib import Path


# Resolve data files from the repository location, not the current directory.
BASE_DIR = Path(__file__).resolve().parent
INTERFACE = "eth1"
# Capture only LAN traffic so alerts retain the real client IP and are not
# duplicated when the same client request is also seen after NAT on eth0.
CAPTURE_INTERFACES = [INTERFACE]
AI_DOMAINS_FILE = BASE_DIR / "data" / "ai_domains.txt"
APPROVED_DOMAINS_FILE = BASE_DIR / "data" / "approved_domains.txt"
DB_PATH = BASE_DIR / "data" / "events.db"
