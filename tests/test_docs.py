"""The docs say what the code does: one version everywhere, and the files they point at
exist."""

import re
from pathlib import Path

import journey_walker

TOP = Path(__file__).resolve().parents[1]


def test_the_version_is_the_same_everywhere() -> None:
    version = journey_walker.__version__
    cff = (TOP / "CITATION.cff").read_text(encoding="utf-8")
    assert f"version: {version}\n" in cff
    changelog = (TOP / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.search(r"^## (?!\(?[Uu]nreleased)(\S+)", changelog, re.MULTILINE)
    assert released.group(1) == version  # type: ignore[union-attr]


def test_the_links_between_the_docs_lead_somewhere() -> None:
    for doc in [TOP / "README.md", TOP / "CONTRIBUTING.md", TOP / "SECURITY.md",
                *(TOP / "docs").glob("*.md"), *(TOP / "src").rglob("README.md")]:
        text = doc.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?://|#)([^)\s]+)\)", text):
            assert (doc.parent / target.split("#")[0]).exists(), f"{doc.name}: {target}"


def test_the_readme_has_no_relative_links() -> None:
    """The README is also the page on PyPI, where a relative link leads nowhere. Its
    links to this repo are full ones, and the files they name exist."""
    text = (TOP / "README.md").read_text(encoding="utf-8")
    assert not re.findall(r"\]\((?!https?://|#)([^)\s]+)\)", text)
    here = "https://github.com/msr2604/mobile-journey-walker/blob/main/"
    files = re.findall(r"\]\(" + re.escape(here) + r"([^)#\s]+)", text)
    assert len(files) >= 8
    for name in files:
        assert (TOP / name).exists(), name
