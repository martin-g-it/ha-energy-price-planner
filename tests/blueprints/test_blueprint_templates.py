"""Mistakes in a template that only show once an automation runs."""

from pathlib import Path
import re

import pytest

BLUEPRINTS = Path(__file__).parents[2] / "custom_components/energy_price_planner/blueprints/automation/energy_price_planner"


@pytest.mark.parametrize("path", sorted(BLUEPRINTS.glob("*.yaml")), ids=lambda path: path.stem)
def test_stored_window_start_is_parsed_before_use(path: Path) -> None:
    """A variable holding a time is text in the next step, so arithmetic on it raises."""
    unparsed = re.findall(r"\b\w*_window_start(?: [+-] |\s*\|\s*as_local)", path.read_text())

    assert unparsed == []
