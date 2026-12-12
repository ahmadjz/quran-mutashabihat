import json
from pathlib import Path

import pytest


@pytest.fixture(scope='module')
def release8_snapshot():
    """Immutable authoring states and migration report from the reviewed v8 build."""
    return json.loads((Path(__file__).parent / 'fixtures/merge-release-8.json').read_text())
