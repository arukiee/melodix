from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.factory import create_app
from app.models.user import User

client = TestClient(create_app())


def _search(query):
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == "student1@melodix.app").one()
        headers = {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}
    response = client.get("/social/friends/search", params={"q": query}, headers=headers)
    assert response.status_code == 200
    return response


def test_friend_search_does_not_reveal_or_enumerate_emails():
    for query in ("@", "%", "_", "melodix.app", "student6@"):
        assert _search(query).json() == []
    assert "@" not in _search("Student").text


def test_friend_search_finds_people_by_name_or_exact_email():
    assert "Student Six" in {row["full_name"] for row in _search("six").json()}
    assert [row["full_name"] for row in _search("STUDENT6@melodix.app").json()] == ["Student Six"]
