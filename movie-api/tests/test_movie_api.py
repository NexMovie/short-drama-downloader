import sys
import os

# Add parent directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_root_and_health():
    r1 = client.get("/")
    assert r1.status_code == 200
    assert r1.json()["status"] == "online"

    r2 = client.get("/health")
    assert r2.status_code == 200
    assert r2.json()["status"] == "healthy"

def test_supported_platforms():
    for prefix in ["/api", "/api/v1"]:
        r = client.get(f"{prefix}/movie/supported-platforms")
        assert r.status_code == 200
        platforms = [p["id"] for p in r.json()]
        expected = ["reelshort", "shortflix", "dramabox", "netshort", "shortmax", "goodshort", "flextv", "tencent"]
        for exp in expected:
            assert exp in platforms, f"Expected {exp} in platforms, got {platforms}"

def test_detect_platform():
    cases = [
        ("https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat", "shortflix"),
        ("https://www.reelshort.com/en/full-episodes/the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7", "reelshort"),
        ("https://www.dramabox.com/drama/42000028173/Love-Is-A-Dangerous-Game", "dramabox"),
        ("https://netshort.com/episode/reborn-in-the-ice-infinite-upgrades-2101150470908960769", "netshort"),
        ("https://www.shortmax.com/drama/the-muggle-kingpin-15738", "shortmax"),
        ("https://www.goodshort.com/drama/his-forgotten-wife-is-a-mafia-principessa-31001792583", "goodshort"),
        ("https://www.flextv.cc/episodes/episode-1-awakening-of-the-shadow-king-r0OBpkAnXA", "flextv"),
        ("https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html", "tencent"),
        ("https://wetv.vip/en/play/9wcw50c08huomxh/z41029wg748-Tai_Sui", "tencent"),
    ]
    for url, exp_plat in cases:
        r = client.get(f"/api/movie/detect?url={url}")
        assert r.status_code == 200
        assert r.json()["platform"] == exp_plat
        assert r.json()["supported"] is True

    # Unknown
    r_un = client.get("/api/movie/detect?url=https://unknown-service.com/movie/test")
    assert r_un.status_code == 200
    assert r_un.json()["platform"] == "unknown"
    assert r_un.json()["supported"] is False

def test_shortflix_content_get():
    url = "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
    r = client.get(f"/api/movie/content?url={url}")
    assert r.status_code == 200
    data = r.json()
    assert data["platform"] == "shortflix"
    assert "Demon Lord" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0
    ep1 = data["episodes"][0]
    assert ep1["episode_number"] == 1
    assert ep1["stream_url"] is not None
    assert ep1["stream_url"].endswith(".m3u8")

def test_reelshort_content_post():
    url = "https://www.reelshort.com/episodes/episode-1-the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7-vh535sk0vc"
    r = client.post("/api/movie/content", json={"url": url})
    assert r.status_code == 200
    data = r.json()
    assert data["platform"] == "reelshort"
    assert "Alpha" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0

def test_dramabox_content_post():
    url = "https://www.dramabox.com/drama/42000028173/Love-Is-A-Dangerous-Game"
    r = client.post("/api/movie/content", json={"url": url})
    assert r.status_code == 200
    data = r.json()
    assert data["platform"] == "dramabox"
    assert "Dangerous Game" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0
    # First episode should have direct 720p stream
    assert data["episodes"][0]["stream_url"] is not None
    assert ".mp4" in data["episodes"][0]["stream_url"]

def test_netshort_content_post():
    url = "https://netshort.com/episode/reborn-in-the-ice-infinite-upgrades-2101150470908960769"
    r = client.post("/api/movie/content", json={"url": url})
    assert r.status_code == 200
    data = r.json()
    assert data["platform"] == "netshort"
    assert "Reborn in the Ice" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0
    assert data["episodes"][0]["stream_url"] is not None

def test_goodshort_content_post():
    url = "https://www.goodshort.com/drama/his-forgotten-wife-is-a-mafia-principessa-31001792583"
    r = client.post("/api/movie/content", json={"url": url})
    assert r.status_code == 200
    data = r.json()
    assert data["platform"] == "goodshort"
    assert "Mafia Principessa" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0

# ==================== LISTING, TRENDING & GENRES TESTS ====================

def test_movie_trending():
    r = client.get("/api/v1/movie/trending?limit=15")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] > 0
    assert len(data["items"]) <= 15
    first = data["items"][0]
    assert "title" in first
    assert "platform" in first
    assert "url" in first

def test_movie_listing():
    r = client.get("/api/v1/movie/list?page=1&limit=20")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] > 0
    assert data["page"] == 1
    assert data["limit"] == 20
    assert len(data["items"]) <= 20

def test_platform_filter_listing():
    for plat in ["reelshort", "shortflix", "dramabox", "netshort"]:
        r = client.get(f"/api/v1/movie/list?platform={plat}&limit=5")
        assert r.status_code == 200
        data = r.json()
        for item in data["items"]:
            assert item["platform"] == plat

def test_movie_genres():
    r = client.get("/api/v1/movie/genres")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] > 0
    genres = [g["name"].lower() for g in data["genres"]]
    assert any("romance" in g or "drama" in g or "fantasy" in g or "billionaire" in g for g in genres)

def test_movie_by_genre():
    r = client.get("/api/v1/movie/genres/romance?limit=5")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data

def test_invalid_requests():
    # Unsupported URL
    r1 = client.post("/api/movie/content", json={"url": "https://unknown.com/video/123"})
    assert r1.status_code == 400

    # Empty URL
    r2 = client.post("/api/movie/content", json={"url": ""})
    assert r2.status_code == 400

if __name__ == "__main__":
    print("Running extended tests for movie-api with all platforms...")
    test_root_and_health()
    print("✓ test_root_and_health passed")
    test_supported_platforms()
    print("✓ test_supported_platforms passed")
    test_detect_platform()
    print("✓ test_detect_platform passed")
    test_shortflix_content_get()
    print("✓ test_shortflix_content_get passed")
    test_reelshort_content_post()
    print("✓ test_reelshort_content_post passed")
    test_dramabox_content_post()
    print("✓ test_dramabox_content_post passed")
    test_netshort_content_post()
    print("✓ test_netshort_content_post passed")
    test_goodshort_content_post()
    print("✓ test_goodshort_content_post passed")
    test_movie_trending()
    print("✓ test_movie_trending passed")
    test_movie_listing()
    print("✓ test_movie_listing passed")
    test_platform_filter_listing()
    print("✓ test_platform_filter_listing passed")
    test_movie_genres()
    print("✓ test_movie_genres passed")
    test_movie_by_genre()
    print("✓ test_movie_by_genre passed")
    test_invalid_requests()
    print("✓ test_invalid_requests passed")
    print("\n🎉 ALL 14 TESTS FOR ALL 7 DRAMA PLATFORMS PASSED SUCCESSFULLY!")
