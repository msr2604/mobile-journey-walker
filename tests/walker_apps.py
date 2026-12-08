"""The apps the tests walk: the example catalog in examples/app.toml (Wikipedia)."""

from pathlib import Path

from journey_core.catalog import App, find_in, read_catalog

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def find_app(key: str) -> App:
    """Look an app up in examples/app.toml by id, name or package."""
    return find_in(read_catalog(EXAMPLES / "app.toml"), key)
