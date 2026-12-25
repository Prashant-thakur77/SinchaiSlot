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


def test_every_link_to_a_heading_finds_it():
    slug = lambda title: re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")  # noqa: E731  as GitHub does it
    for doc in DOCS:
        for target, heading in re.findall(r"\]\((?!https?:)([^)#]*)#([^)]+)\)", doc.read_text()):
            page = (doc.parent / target) if target else doc
            assert heading in {slug(t) for t in re.findall(r"^#+ (.+)$", page.read_text(), re.M)}, f"{doc.relative_to(ROOT)}: {target}#{heading}"


def test_no_document_shows_a_placeholder():
    for doc in DOCS:
        text = re.sub(r"```.*?```|`[^`]*`", "", doc.read_text(), flags=re.S)
        assert not re.search(r"\{[\w.]+[\[(:]|[₹(]None|None[%)]|\bnan\b", text), f"{doc.relative_to(ROOT)}: {re.search(r'.{0,60}(?:[{][^}]*|None|nan)', text).group()}"


def test_every_path_named_in_the_readme_exists():
    for path in re.findall(r"`((?:services|docs|apps|packages|reports|tests)/[\w./-]+)`", (ROOT / "README.md").read_text()):
        assert (ROOT / path).exists(), path


def test_every_name_in_the_village_can_be_said_in_hindi():
    from sinchai_api.agents.i18n import PEOPLE
    from sinchai_api.seed import NAMES

    assert not {w for name in NAMES for w in name.split()} - set(PEOPLE)


def test_the_published_day_ends_with_one_receipt_for_what_was_told():
    import json

    day = json.loads((ROOT / "reports" / "story_replay.json").read_text())
    assert day["receipt"]["m3"] == day["ramesh_m3"] and round(day["receipt"]["amount_rs"]) == 284


def test_the_evidence_for_the_controller_was_made_from_the_firmware_as_it_is_now():
    import json

    from firmware_bench import source_sha256

    evidence = json.loads((ROOT / "reports" / "firmware.json").read_text())
    assert evidence.get("source_sha256") == source_sha256(), "the firmware changed: run `make firmware-evidence`"
