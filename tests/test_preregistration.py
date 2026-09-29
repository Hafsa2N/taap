"""Pre-registrations are only real if enforced: the fixed part of each file must not change."""
import hashlib
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
MARKER = b"*Addenda below this line only.*"


def test_phase4_opportunity_prereg_unchanged():
    body = (DOCS / "prereg_phase4_opportunity.md").read_bytes()
    fixed = body[:body.index(MARKER) + len(MARKER)]
    recorded = (DOCS / "prereg_phase4_opportunity.sha256").read_text().split()[0]
    assert hashlib.sha256(fixed).hexdigest() == recorded, "pre-registered text changed; add a dated addendum instead"


def test_exp_a_protocol_unchanged():
    body = (DOCS / "protocol_exp_a.md").read_bytes()
    fixed = body[:body.index(MARKER) + len(MARKER)]
    recorded = (DOCS / "protocol_exp_a.sha256").read_text().split()[0]
    assert hashlib.sha256(fixed).hexdigest() == recorded, "locked protocol changed; add a dated addendum instead"
