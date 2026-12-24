"""What the documents point to has to exist."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]


def test_every_test_named_in_a_document_exists():
    written = "\n".join(p.read_text() for p in (ROOT / "tests").glob("test_*.py"))
    for doc in DOCS:
        for name in re.findall(r"`(test_\w+)`", doc.read_text()):
            assert f"def {name}(" in written, f"{doc.name} names {name}, which is not there"


def test_every_link_into_the_repository_opens():
    for doc in DOCS:
        for target in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", doc.read_text()):
            assert (doc.parent / target).exists(), f"{doc.relative_to(ROOT)} links to {target}"


def test_every_path_named_in_the_readme_exists():
    for path in re.findall(r"`((?:services|docs|apps|packages|reports|tests)/[\w./-]+)`", (ROOT / "README.md").read_text()):
        assert (ROOT / path).exists(), path
