"""Exercise HTTP validation, background work, and existing task polling."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app
from services import subtitle_controller
from services.subtitles import SubtitleError


class SubtitleAPITest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        def db_override():
            with self.sessions() as db:
                yield db
        app.dependency_overrides[get_db] = db_override
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(self.engine.dispose)
        self.session_patch = patch.object(subtitle_controller, "SessionLocal", self.sessions)
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)
        self.client = TestClient(app)

    def test_starts_task_and_existing_poll_endpoint_returns_result(self):
        result = {"srt_path": "/tmp/subtitles.srt", "origin": "original", "review_count": 0}
        with patch.object(subtitle_controller.subtitle_service, "create", return_value=result):
            response = self.client.post("/api/subtitles", json={"url": "https://example.com/video", "language": "zh"})
        self.assertEqual(response.status_code, 202)
        task = response.json()
        self.assertEqual(task["type"], "SubtitleCreation")
        polled = self.client.get(f"/api/tasks/{task['id']}").json()
        self.assertEqual(polled["status"], "Completed")
        self.assertEqual(polled["progress"], 100)
        self.assertEqual(polled["config"]["result"], result)
        self.assertEqual(self.client.get("/api/tasks").status_code, 200)

    def test_failure_is_visible_in_task_instead_of_success(self):
        with patch.object(subtitle_controller.subtitle_service, "create", side_effect=SubtitleError("Source unavailable")):
            response = self.client.post("/api/subtitles", json={"url": "https://example.com/video"})
        task = self.client.get(f"/api/tasks/{response.json()['id']}").json()
        self.assertEqual(task["status"], "Failed")
        self.assertEqual(task["config"]["error"], "Source unavailable")
        self.assertNotIn("result", task["config"])

    def test_invalid_requests_do_not_create_tasks(self):
        for payload in ({"url": "file:///etc/passwd"}, {"url": "https://example.com", "language": "all,.*"},
                        {"url": "https://example.com", "output_dir": ""},
                        {"url": "https://example.com", "model": "tiny"}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/subtitles", json=payload).status_code, 422)
        self.assertEqual(self.client.get("/api/tasks").json(), [])


if __name__ == "__main__":
    unittest.main()
