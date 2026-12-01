import pytest

from testbed import app as app_module


@pytest.fixture(autouse=True)
def enable_researcher_access_for_tests():
    previous = app_module.app.config.get("TESTING", False)
    app_module.app.config["TESTING"] = True
    yield
    app_module.app.config["TESTING"] = previous
