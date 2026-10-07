"""Generate dnsmasq rules for AI domains that are not approved."""

from pathlib import Path
import sys

# Add the repository root so this script works from any current directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from config import AI_DOMAINS_FILE, APPROVED_DOMAINS_FILE  # noqa: E402


OUTPUT_FILE = Path(__file__).resolve().parent / "shadowguard-blocklist.conf"


def load_domains(file_path):
    """Read a domain list, ignoring blank lines and comments."""
    domains = set()
    with file_path.open("r", encoding="utf-8") as domain_file:
        for line in domain_file:
            name = line.split("#", 1)[0].strip().lower().strip(".")
            if name:
                domains.add(name)
    return domains


def generate_blocklist():
    """Write one dnsmasq address rule per unapproved AI domain."""
    ai_domains = load_domains(AI_DOMAINS_FILE)
    approved_domains = load_domains(APPROVED_DOMAINS_FILE)
    blocked_domains = sorted(ai_domains - approved_domains)

    # dnsmasq applies each address rule to the domain and its subdomains.
    # Return sink addresses for both record families.
    rules = []
    for domain in blocked_domains:
        rules.append(f"address=/{domain}/0.0.0.0")
        rules.append(f"address=/{domain}/::")
    OUTPUT_FILE.write_text("\n".join(rules) + ("\n" if rules else ""), encoding="utf-8")
    print(f"Wrote {len(rules)} blocking rules to {OUTPUT_FILE}")


if __name__ == "__main__":
    generate_blocklist()
