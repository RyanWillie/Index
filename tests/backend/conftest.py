import os
import tempfile
import uuid
from pathlib import Path

import pytest


# Ensure tests don't touch the user's real database.
TEST_DB_PATH = Path(tempfile.gettempdir()) / f"architecture-tool-test-{uuid.uuid4().hex}.db"
os.environ.setdefault("DATABASE_PATH", str(TEST_DB_PATH))
os.environ.setdefault("ANTHROPIC_API_KEY", "")


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    yield
    TEST_DB_PATH.unlink(missing_ok=True)
