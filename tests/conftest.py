import os

import pytest

# Keep tests independent of a developer's local .env.
os.environ.setdefault("MAX_RETRIES", "3")


@pytest.fixture
def pg_url():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; skipping PostgreSQL integration tests")
    return url
