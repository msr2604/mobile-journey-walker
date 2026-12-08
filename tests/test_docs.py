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
    assert re.search(r"^## (\S+)", changelog, re.MULTILINE).group(1) == version  # type: ignore[union-attr]


def test_the_links_between_the_docs_lead_somewhere() -> None:
    for doc in [TOP / "README.md", TOP / "CONTRIBUTING.md", TOP / "docs" / "SIMILAR.md",
                *(TOP / "src").rglob("README.md")]:
        text = doc.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?://|#)([^)\s]+)\)", text):
            assert (doc.parent / target.split("#")[0]).exists(), f"{doc.name}: {target}"
