"""Integration checks for health probes and request throttling.

Run with ``python -m unittest discover -s tests -v``.
"""

import time
import unittest
from unittest.mock import patch

from sqlalchemy.exc import SQLAlchemyError

from fanpage import create_app
from fanpage.config import Config
from fanpage.extensions import db
from fanpage.models import Folder


class OperationsTests(unittest.TestCase):
    def make_app(self, **overrides):
        settings = {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_ENGINE_OPTIONS": {},
            "ADMIN_PASSWORD": "test-secret",
            "RATELIMIT_APPLICATION": "3 per minute",
            "RATELIMIT_ADMIN_VERIFY": "5 per minute",
            "RATELIMIT_STORAGE_URI": "memory://",
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_HEADERS_ENABLED": True,
            "RATELIMIT_HEADER_RETRY_AFTER_VALUE": "delta-seconds",
            "TRUSTED_PROXY_HOPS": 0,
        }
        settings.update(overrides)
        self.app = create_app(type("TestConfig", (Config,), settings))
        self.client = self.app.test_client()
        self.addCleanup(self.dispose_app, self.app)

    @staticmethod
    def dispose_app(app):
        with app.app_context():
            db.session.remove()
            db.engine.dispose()

    def test_health_checks_database_without_authentication(self):
        self.make_app()
        with patch.object(db.session, "execute", wraps=db.session.execute) as execute:
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        execute.assert_called_once()

    def test_health_reports_database_failure_and_recovers(self):
        self.make_app()
        with (
            patch.object(
                db.session,
                "execute",
                side_effect=SQLAlchemyError("private database connection details"),
            ),
            patch.object(db.session, "rollback") as rollback,
            self.assertLogs(self.app.logger, level="ERROR"),
        ):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {"status": "error"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn("private", response.get_data(as_text=True))
        rollback.assert_called_once()
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_api_budget_is_shared_across_routes_and_methods(self):
        self.make_app()
        headers = {"x-admin-key": "test-secret"}
        self.assertEqual(self.client.get("/api/folders").status_code, 200)
        self.assertEqual(
            self.client.post("/api/admin/verify", headers=headers).status_code, 200
        )
        created = self.client.post(
            "/api/folders", data={"name": "An album"}, headers=headers
        )
        self.assertEqual(created.status_code, 201)
        folder_id = created.get_json()["folder"]["id"]

        response = self.client.delete(f"/api/folders/{folder_id}", headers=headers)

        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            response.get_json(),
            {"error": "Too many requests. Please try again later."},
        )
        self.assertEqual(response.headers["X-RateLimit-Limit"], "3")
        self.assertEqual(response.headers["X-RateLimit-Remaining"], "0")
        self.assertGreater(int(response.headers["Retry-After"]), 0)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Folder, folder_id))

    def test_api_budgets_are_separate_for_each_client_ip(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute")
        first_ip = {"REMOTE_ADDR": "198.51.100.1"}
        second_ip = {"REMOTE_ADDR": "198.51.100.2"}
        self.assertEqual(
            self.client.get("/api/folders", environ_overrides=first_ip).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/folders", environ_overrides=first_ip).status_code,
            429,
        )
        self.assertEqual(
            self.client.get("/api/folders", environ_overrides=second_ip).status_code,
            200,
        )

    def test_untrusted_forwarded_header_cannot_reset_budget(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute")
        first = self.client.get(
            "/api/folders", headers={"X-Forwarded-For": "198.51.100.1"}
        )
        second = self.client.get(
            "/api/folders", headers={"X-Forwarded-For": "198.51.100.2"}
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)

    def test_configured_proxy_uses_forwarded_client_ip(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute", TRUSTED_PROXY_HOPS=1)
        proxy = {"REMOTE_ADDR": "127.0.0.1"}
        first = self.client.get(
            "/api/folders",
            headers={"X-Forwarded-For": "198.51.100.1"},
            environ_overrides=proxy,
        )
        repeated = self.client.get(
            "/api/folders",
            headers={"X-Forwarded-For": "198.51.100.1"},
            environ_overrides=proxy,
        )
        second = self.client.get(
            "/api/folders",
            headers={"X-Forwarded-For": "198.51.100.2"},
            environ_overrides=proxy,
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(repeated.status_code, 429)
        self.assertEqual(second.status_code, 200)

    def test_admin_verification_has_stricter_limit_for_all_attempts(self):
        self.make_app(RATELIMIT_APPLICATION="120 per minute")
        for index in range(5):
            headers = {"x-admin-key": "test-secret"} if index % 2 else {}
            response = self.client.post("/api/admin/verify", headers=headers)
            self.assertEqual(response.status_code, 200 if headers else 401)

        response = self.client.post(
            "/api/admin/verify", headers={"x-admin-key": "test-secret"}
        )
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["X-RateLimit-Limit"], "5")
        self.assertGreater(int(response.headers["Retry-After"]), 0)
        self.assertEqual(self.client.get("/api/folders").status_code, 200)

    def test_throttling_keeps_health_site_and_static_files_available(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute")
        self.assertEqual(self.client.get("/api/folders").status_code, 200)
        self.assertEqual(self.client.get("/api/folders").status_code, 429)

        for path in ("/health", "/", "/js/api.js", "/css/styles.css"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()

    def test_health_and_static_requests_do_not_consume_api_budget(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute")
        for path in ("/health", "/health", "/js/api.js", "/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            response.close()

        self.assertEqual(self.client.get("/api/folders").status_code, 200)
        self.assertEqual(self.client.get("/api/folders").status_code, 429)

    def test_api_budget_resets_when_its_window_expires(self):
        self.make_app(RATELIMIT_APPLICATION="1 per minute")
        start = time.time()
        # Replace only this storage module's clock; Flask and SQLAlchemy keep
        # their real clocks, and no sleep is needed to exercise expiry.
        with patch("limits.storage.memory.time") as clock:
            clock.time.return_value = start
            self.assertEqual(self.client.get("/api/folders").status_code, 200)
            self.assertEqual(self.client.get("/api/folders").status_code, 429)
            clock.time.return_value = start + 59
            self.assertEqual(self.client.get("/api/folders").status_code, 429)
            clock.time.return_value = start + 61
            self.assertEqual(self.client.get("/api/folders").status_code, 200)
            self.assertEqual(self.client.get("/api/folders").status_code, 429)

    def test_app_instances_keep_independent_counters_and_configuration(self):
        self.make_app(
            RATELIMIT_APPLICATION="2 per minute", RATELIMIT_ADMIN_VERIFY="1 per minute"
        )
        first_app, first_client = self.app, self.client
        self.assertEqual(first_client.get("/api/folders").status_code, 200)

        self.make_app(
            RATELIMIT_APPLICATION="2 per minute", RATELIMIT_ADMIN_VERIFY="2 per minute"
        )
        second_client = self.client
        self.assertEqual(second_client.get("/api/folders").status_code, 200)
        self.assertEqual(first_client.get("/api/folders").status_code, 200)
        self.assertEqual(first_client.get("/api/folders").status_code, 429)
        self.assertEqual(second_client.get("/api/folders").status_code, 200)
        self.assertEqual(second_client.get("/api/folders").status_code, 429)

        # A fresh IP has a full application budget in each app, so these
        # requests also distinguish their different admin-verification limits.
        options = {
            "headers": {"x-admin-key": "test-secret"},
            "environ_overrides": {"REMOTE_ADDR": "198.51.100.9"},
        }
        self.assertEqual(
            first_client.post("/api/admin/verify", **options).status_code, 200
        )
        self.assertEqual(
            first_client.post("/api/admin/verify", **options).status_code, 429
        )
        self.assertEqual(
            second_client.post("/api/admin/verify", **options).status_code, 200
        )
        self.assertEqual(
            second_client.post("/api/admin/verify", **options).status_code, 200
        )

        first_limiter = next(iter(first_app.extensions["limiter"]))
        second_limiter = next(iter(self.app.extensions["limiter"]))
        self.assertIsNot(first_limiter.storage, second_limiter.storage)


if __name__ == "__main__":
    unittest.main()
