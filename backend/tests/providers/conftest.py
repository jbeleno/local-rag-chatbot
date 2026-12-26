import pytest

from tests.providers.fake_server import FakeServer


@pytest.fixture
def server():
    with FakeServer() as fake:
        yield fake
