import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_search_prefers_exact_local_song():
    with TestClient(app) as client:
        response = client.get("/songs/search", params={"q": "Test Song Test Artist"})
    assert response.status_code == 200
    item, = response.json()
    assert (item["title"], item["artist"], item["provider"]) == ("Test Song", "Test Artist", "Local Library")
    assert item["arrangement_status"] != "validated"
    assert not {"youtube_id", "channel", "video"} & item.keys()


@pytest.mark.parametrize("metadata", [
    {"spotify_track_id": "1301WleyT98MSxVHPZCA6M", "title": "Shape of You", "artist": "Ed Sheeran"},
    {"title": "Baby", "artist": "Justin Bieber"},
])
def test_metadata_does_not_trigger_automatic_source_substitution(metadata):
    with TestClient(app) as client:
        assert client.post("/songs/select", json=metadata).status_code == 401
        login = client.post("/auth/login", data={"username": "student1@example.com", "password": "student123"})
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        response = client.post("/songs/select", json=metadata, headers=headers)
        assert response.status_code == 422
        assert "Upload" in response.json()["detail"]
