"""Integration checks for adding videos and persisting album video order."""

import unittest
from unittest.mock import patch

from fanpage import create_app
from fanpage.config import Config
from fanpage.extensions import db


class VideoOrderTests(unittest.TestCase):
    def make_app(self):
        settings = {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "ADMIN_PASSWORD": "test-secret",
            "RATELIMIT_APPLICATION": "1000 per minute",
            "RATELIMIT_ADMIN_VERIFY": "100 per minute",
            "RATELIMIT_STORAGE_URI": "memory://",
            "TRUSTED_PROXY_HOPS": 0,
        }
        self.app = create_app(type("TestConfig", (Config,), settings))
        self.client = self.app.test_client()
        self.addCleanup(self.dispose_app, self.app)

    @staticmethod
    def dispose_app(app):
        with app.app_context():
            db.session.remove()
            db.engine.dispose()

    def setUp(self):
        self.make_app()
        self.headers = {"x-admin-key": "test-secret"}
        response = self.client.post(
            "/api/folders", data={"name": "An album"}, headers=self.headers
        )
        self.assertEqual(response.status_code, 201)
        self.folder_id = response.get_json()["folder"]["id"]

    def add_video(self, video_id, title):
        with patch("fanpage.api.videos.fetch_metadata", return_value=(True, title)):
            response = self.client.post(
                f"/api/folders/{self.folder_id}/videos",
                json={"url": f"https://youtu.be/{video_id}", "title": title},
                headers=self.headers,
            )
        self.assertEqual(response.status_code, 201)
        return response.get_json()["video"]

    def listed_videos(self):
        folders = self.client.get("/api/folders").get_json()["folders"]
        return folders[0]["videos"]

    def test_new_videos_keep_insertion_order(self):
        first = self.add_video("aaaaaaaaaaa", "First")
        second = self.add_video("bbbbbbbbbbb", "Second")

        self.assertLess(first["position"], second["position"])
        self.assertEqual(
            [video["id"] for video in self.listed_videos()],
            [first["id"], second["id"]],
        )

    def test_reorder_is_saved_and_returned_in_new_order(self):
        first = self.add_video("aaaaaaaaaaa", "First")
        second = self.add_video("bbbbbbbbbbb", "Second")
        third = self.add_video("ccccccccccc", "Third")

        response = self.client.patch(
            f"/api/folders/{self.folder_id}/videos/order",
            json={"videoIds": [third["id"], first["id"], second["id"]]},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [video["id"] for video in response.get_json()["videos"]],
            [third["id"], first["id"], second["id"]],
        )
        self.assertEqual(
            [video["id"] for video in self.listed_videos()],
            [third["id"], first["id"], second["id"]],
        )

    def test_reorder_requires_every_video_exactly_once(self):
        first = self.add_video("aaaaaaaaaaa", "First")
        second = self.add_video("bbbbbbbbbbb", "Second")
        url = f"/api/folders/{self.folder_id}/videos/order"

        for ids in ([first["id"]], [first["id"], second["id"], first["id"]]):
            with self.subTest(ids=ids):
                response = self.client.patch(
                    url, json={"videoIds": ids}, headers=self.headers
                )
                self.assertEqual(response.status_code, 400)

    def test_reorder_requires_admin(self):
        first = self.add_video("aaaaaaaaaaa", "First")
        response = self.client.patch(
            f"/api/folders/{self.folder_id}/videos/order",
            json={"videoIds": [first["id"]]},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
