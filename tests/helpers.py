"""Shared test helpers: fixture loading with no network and no API key."""

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"
    ),
)

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

# Fixed "now" so age-based analysis of recorded fixtures is deterministic.
NOW = datetime(2026, 12, 2, 16, 0, 0, tzinfo=timezone.utc)


def load_fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return json.load(handle)
