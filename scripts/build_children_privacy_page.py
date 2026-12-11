"""Build the public "Children and privacy" page (EIP-ESR0062-005 D-1) from
docs/user/CHILDREN_AND_PRIVACY.md: one self-contained index.html, no scripts,
nothing fetched from elsewhere.

    python scripts/build_children_privacy_page.py OUT_DIR

Writes OUT_DIR/index.html and OUT_DIR/.nojekyll and prints the source commit,
the size and the SHA-256 of the page. The output is published by the
Programme Sponsor in the separate public page repository; nothing here
publishes anything.

Recovered at ESR-0063 WP6 from the session record where it was first written
(ESR-0062 WP5), so a rebuild no longer depends on that record; a test rebuilds
the published 1.0 page from its source at `db0f9ef` and checks the published
SHA-256 (86c51bd9...331c), so the recipe is proven, not remembered.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "docs" / "user" / "CHILDREN_AND_PRIVACY.md"

_TEMPLATE = """<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>Children and privacy - JARVIS</title>
<style>
:root {{ --bg: #fbfaf7; --fg: #1f2328; --muted: #57606a; --line: #d8dee4; --accent: #0b5cad; --panel: #f1efe9; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg: #16181c; --fg: #e6e8eb; --muted: #a0a8b2; --line: #343a42; --accent: #7cb7ff; --panel: #1f2329; }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--fg); font: 17px/1.6 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 46rem; margin: 0 auto; padding: 2rem 16px 4rem; }}
h1 {{ font-size: 2rem; line-height: 1.2; margin: 0 0 .5rem; }}
h2 {{ font-size: 1.4rem; margin: 2.5rem 0 .75rem; }}
h3 {{ font-size: 1.1rem; margin: 2rem 0 .5rem; }}
a {{ color: var(--accent); }}
hr {{ border: 0; border-top: 1px solid var(--line); margin: 2rem 0; }}
code {{ font-size: .9em; background: var(--panel); padding: .1em .3em; border-radius: 4px; }}
table {{ border-collapse: collapse; width: 100%; display: block; overflow-x: auto; margin: 1rem 0; }}
th, td {{ border: 1px solid var(--line); padding: .5rem .65rem; text-align: left; vertical-align: top; }}
th {{ background: var(--panel); }}
h2:first-of-type + ul {{ background: var(--panel); border-radius: 8px; padding: 1rem 1rem 1rem 2.2rem; font-size: 1.05rem; }}
footer {{ color: var(--muted); font-size: .85rem; border-top: 1px solid var(--line); margin-top: 3rem; padding-top: 1rem; }}
</style>
</head>
<body>
<main>
{body}
<footer>Built from <code>docs/user/CHILDREN_AND_PRIVACY.md</code> at commit <code>{commit}</code> of the JARVIS repository.</footer>
</main>
</body>
</html>
"""


def build_page(markdown: str, commit: str) -> str:
    """The page for `markdown` (the source document) built at `commit`."""

    body = MarkdownIt("commonmark").enable("table").render(markdown)
    body = body.replace('<a href="http', '<a rel="noopener" href="http')
    return _TEMPLATE.format(body=body, commit=commit)


def source_commit(source: Path = SOURCE) -> str:
    """The short commit that last changed the source document."""

    return subprocess.run(
        ["git", "log", "-1", "--format=%h", "--", str(source)],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO,
    ).stdout.strip()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__.splitlines()[0])
        print("usage: python scripts/build_children_privacy_page.py OUT_DIR")
        return 2
    out_dir = Path(args[0])
    commit = source_commit()
    html = build_page(SOURCE.read_text(encoding="utf-8"), commit)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8", newline="\n")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    data = (out_dir / "index.html").read_bytes()
    print("commit", commit, "bytes", len(data), "sha256", hashlib.sha256(data).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
