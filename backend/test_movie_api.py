from fastapi.testclient import TestClient
import main

client = TestClient(main.app)

def test_supported_platforms():
    response = client.get("/api/movie/supported-platforms")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    platform_ids = [p["id"] for p in data]
    assert "shortflix" in platform_ids
    assert "reelshort" in platform_ids

def test_detect_platform():
    # ShortFlix
    r1 = client.get("/api/movie/detect?url=https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat")
    assert r1.status_code == 200
    assert r1.json()["platform"] == "shortflix"
    assert r1.json()["supported"] is True

    # ReelShort
    r2 = client.get("/api/movie/detect?url=https://www.reelshort.com/en/full-episodes/the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7")
    assert r2.status_code == 200
    assert r2.json()["platform"] == "reelshort"
    assert r2.json()["supported"] is True

    # Unknown
    r3 = client.get("/api/movie/detect?url=https://example.com/movie/test")
    assert r3.status_code == 200
    assert r3.json()["platform"] == "unknown"
    assert r3.json()["supported"] is False

def test_shortflix_content_get():
    url = "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
    response = client.get(f"/api/movie/content?url={url}")
    assert response.status_code == 200
    data = response.json()
    assert data["platform"] == "shortflix"
    assert "Demon Lord" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0
    ep1 = data["episodes"][0]
    assert ep1["episode_number"] == 1
    assert ep1["stream_url"] is not None
    assert ep1["stream_url"].endswith(".m3u8")

def test_shortflix_content_post():
    url = "https://www.shortflix.net/id/videos/what-the-demon-lord-is-a-cat"
    response = client.post("/api/movie/content", json={"url": url})
    assert response.status_code == 200
    data = response.json()
    assert data["platform"] == "shortflix"
    assert "Demon Lord" in data["title"]
    assert data["total_episodes"] > 0

def test_reelshort_content_post():
    url = "https://www.reelshort.com/episodes/episode-1-the-alpha-s-forbidden-bunny-6ab397e13282a14d03058cf7-vh535sk0vc"
    response = client.post("/api/movie/content", json={"url": url})
    assert response.status_code == 200
    data = response.json()
    assert data["platform"] == "reelshort"
    assert "Alpha" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0

def test_invalid_platform_url():
    response = client.post("/api/movie/content", json={"url": "https://unknownsite.org/video/123"})
    assert response.status_code == 400
    assert "Unsupported platform" in response.json()["detail"]

def test_empty_url():
    response = client.post("/api/movie/content", json={"url": ""})
    assert response.status_code == 400

def test_tencent_detect():
    url = "https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html"
    res = client.get(f"/api/movie/detect?url={url}")
    assert res.status_code == 200
    assert res.json()["platform"] == "tencent"
    assert res.json()["supported"] is True

def test_tencent_content():
    url = "https://v.qq.com/x/cover/mzc00200mtosufd/g4102i34lqo.html"
    res = client.post("/api/movie/content", json={"url": url})
    assert res.status_code == 200
    data = res.json()
    assert data["platform"] == "tencent"
    assert "熊出没" in data["title"]
    assert data["total_episodes"] > 0
    assert len(data["episodes"]) > 0
    assert data["episodes"][0]["episode_number"] == 1

if __name__ == "__main__":
    test_supported_platforms()
    print("✓ test_supported_platforms passed")
    test_detect_platform()
    print("✓ test_detect_platform passed")
    test_shortflix_content_get()
    print("✓ test_shortflix_content_get passed")
    test_shortflix_content_post()
    print("✓ test_shortflix_content_post passed")
    test_reelshort_content_post()
    print("✓ test_reelshort_content_post passed")
    test_tencent_detect()
    print("✓ test_tencent_detect passed")
    test_tencent_content()
    print("✓ test_tencent_content passed")
    test_invalid_platform_url()
    print("✓ test_invalid_platform_url passed")
    test_empty_url()
    print("✓ test_empty_url passed")
    print("ALL TESTS PASSED SUCCESSFULLY!")
