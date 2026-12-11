"""The public "Children and privacy" page build (ESR-0063 WP6).

The build script was recovered from a session record; these tests prove the
recovery: the published 1.0 page is rebuilt byte for byte from its source, so
any future page is built the same way.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from build_children_privacy_page import SOURCE, build_page

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "children_and_privacy_1.0.md"
# The page published at https://rmcneill2828-art.github.io/AI-Project/ on 21
# November 2026 (EIP-ESR0062-005 Section 11.9), built from db0f9ef.
PUBLISHED_1_0_SHA256 = "86c51bd96d8c20a675a85dced056831cd0927e54b5927b6a55050bf0b791331c"


def test_the_published_page_is_rebuilt_byte_for_byte_from_its_source():
    html = build_page(FIXTURE.read_text(encoding="utf-8"), "db0f9ef")
    data = html.encode("utf-8")
    assert len(data) == 11001
    assert hashlib.sha256(data).hexdigest() == PUBLISHED_1_0_SHA256


def test_the_current_page_builds_self_contained():
    html = build_page(SOURCE.read_text(encoding="utf-8"), "0000000")
    assert "<script" not in html.lower()
    assert 'src="http' not in html and "<link" not in html
    assert 'rel="noopener" href="http' in html
    assert "JARVIS Guardian Shell 0.2.2" in html
