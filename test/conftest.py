import pytest

from planc import create_app
from planc.dashboard import store


@pytest.fixture
def app(tmp_path):
    store._frames.clear()
    return create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test",
        "DATABASE": str(tmp_path / "test.db"),
        "PROMPTPAY_NUMBER": "000-000-0000",
        "PROMPTPAY_NAME": "Test Account",
    })


@pytest.fixture
def client(app):
    return app.test_client()


def sign_up(client, email="user@example.com", password="correct-horse", plan="monthly", next_url=""):
    client.post(f"/checkout?next={next_url}", data={"email": email, "password": password, "plan": plan})
    return client.post("/checkout/confirm", data={"agree": "1"})


@pytest.fixture
def member(client):
    sign_up(client)
    return client
