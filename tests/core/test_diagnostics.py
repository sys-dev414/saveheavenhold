# SPDX-License-Identifier: Apache-2.0

import errno
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from guardian_tales.content.versions import client_identity
from guardian_tales.launcher import diagnostics
from guardian_tales.launcher.session import Session, SessionIssue


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "PRIVATE"
        self.session = Session(self.home)
        self.session.client_version = "3.59.0"
        self.updater = Mock()
        self.updater.installed_details.return_value = ("1.4.2", 31)
        self.http = self.enterContext(patch.object(diagnostics, "HTTPConnection"))
        self.connection = self.http.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200

    def install(self):
        content = self.session.content
        (content / "reference").mkdir(parents=True)
        (content / "installers").mkdir()
        (content / "manifest.json").touch()
        (content / "reference/static_data_get.bin").touch()
        (content / "reference/guild_raid_entry_catalog.json").write_bytes(b"{}")
        (content / "installers/PRIVATE.apk").write_bytes(b"PRIVATE")
        (content / "import-report.json").write_text('{"result":"PASS","content_id":"PRIVATE"}')
        (content / "content-manifest.json").write_text(
            json.dumps(
                {
                    "client": client_identity(self.session.client_version),
                    "references": {"guild_raid_entry_catalog.json": {"bytes": 2}},
                    "installers": {"PRIVATE.apk": {"bytes": 7}},
                }
            )
        )
        self.session.panel_port = 17658
        self.session.workers["game"] = Mock()
        self.session.workers["game"].poll.return_value = None

    def report(self, region="KR", issue=None):
        text = diagnostics.report(
            self.session, region, self.home, self.updater, mac=region == "KR", issue=issue
        )
        self.assertNotIn("PRIVATE", text)
        self.assertLess(len(text), 1500)
        return text

    def test_only_safe_fields_and_known_rejected_routes_are_copied(self):
        self.install()
        s = self.session
        s.logs.mkdir()
        s.state.mkdir()
        s.cert.mkdir()
        s.bridge.mkdir()
        log = s.logs / "game.log"
        private = (log, s.state / "server.sqlite3", s.cert / "ca-key.pem")
        for path in private:
            path.write_bytes(b"PRIVATE")
        (s.bridge / "session.json").write_text('{"active":true,"serial":"PRIVATE"}')
        issue = diagnostics.classify(SessionIssue("PRIVATE", "Retry", log=log))
        self.response.read.return_value = json.dumps(
            {
                "service": "Guardian Tales 3.59.0 local",
                "client_version": "3.59.0",
                "account": "PRIVATE",
                "counters": {
                    "rejected_api:/auth/fetch-account": 4,
                    "unsupported_client_version": 1,
                },
                "session_errors": {
                    "rejected_api:/preset/set-presets": 2,
                    "rejected_api:/PRIVATE": 1,
                    "api:/auth/sign-in": 12345,
                    "invalid_or_interrupted_messages": 1,
                    "unsupported_operations": 1,
                    "unsupported_api:PRIVATE": 1,
                    "rejected_api:/item/change-options": "PRIVATE",
                },
            }
        ).encode()
        with patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened:
            text = self.report(issue=issue)
            self.assertTrue(set(private).isdisjoint(call.args[0] for call in opened.call_args_list))
        self.http.assert_called_once_with("127.0.0.1", 17657, timeout=1)
        self.connection.request.assert_called_once_with("GET", "/health")
        self.connection.close.assert_called_once_with()
        for value in (
            "Launcher: 1.4.2",
            "Platform: macOS",
            "Game: 3.59.0 (435)",
            "Installation: Installed",
            "Catalogs: Present (sizes checked)",
            "Imported APKs: Present",
            "Save: Present",
            "Bridge: Restore pending",
            "Game backend",
            "Rejected: /preset/set-presets",
            "Unsupported request",
            "Invalid or interrupted message",
            "current backend session only",
        ):
            self.assertIn(value, text)
        for value in (
            "/auth/sign-in",
            "12345",
            "/item/change-options",
            "/auth/fetch-account",
            "Version mismatch",
        ):
            self.assertNotIn(value, text)

    def test_empty_or_unavailable_session_never_uses_historical_errors(self):
        self.install()
        status = {
            "service": "Guardian Tales 3.59.0 local",
            "client_version": "3.59.0",
            "counters": {"rejected_api:/auth/fetch-account": 7, "unsupported_operations": 1},
        }
        for extra, expected in (
            ({}, "Session errors unavailable"),
            ({"session_errors": ["PRIVATE"]}, "Session errors unavailable"),
            ({"session_errors": {}}, "No recorded request errors"),
        ):
            with self.subTest(extra=extra):
                self.response.read.return_value = json.dumps({**status, **extra}).encode()
                text = self.report()
                self.assertIn(expected, text)
                self.assertNotIn("/auth/fetch-account", text)
                self.assertNotIn("Unsupported request", text)

    def test_latest_four_known_rejections_are_shown_first(self):
        errors = {
            "rejected_api:/auth/sign-in": 10,
            "rejected_api:/auth/fetch-account": 1,
            "rejected_api:/preset/set-presets": 1,
            "rejected_api:/user/claim-daily-attendance": 1,
            "rejected_api:/item/change-options": 1,
            "rejected_api:/PRIVATE": 1,
        }
        self.assertEqual(
            diagnostics._game_signals(errors),
            "Rejected: /item/change-options, /user/claim-daily-attendance, "
            "/preset/set-presets, /auth/fetch-account (more)",
        )

    def test_port_conflict_is_classified_without_copying_exception_messages(self):
        issue = SessionIssue("PRIVATE", "Retry")
        issue.__cause__ = ValueError("PRIVATE")
        issue.__cause__.__cause__ = OSError(errno.EADDRINUSE, "PRIVATE")
        self.assertIn("Local port in use", self.report(issue=diagnostics.classify(issue)))

    def test_incomplete_files_and_untrusted_versions_do_not_trigger_requests(self):
        self.updater.installed_details.return_value = ("PRIVATE", "PRIVATE")
        self.assertIn("Launcher: Unknown", self.report())
        self.install()
        self.assertIn("region mismatch", self.report("Global"))
        (self.session.content / "content-manifest.json").write_text('{"client":"PRIVATE"}')
        self.assertIn("Invalid or unsupported manifest", self.report())
        self.http.assert_not_called()

    def test_unavailable_or_wrong_service_does_not_disclose_response(self):
        self.install()
        self.session.panel_port = 19658
        self.response.status = 302
        self.assertIn("Status unavailable", self.report())
        self.http.assert_called_once_with("127.0.0.1", 19657, timeout=1)
        self.response.read.assert_not_called()
        self.response.status = 200
        self.response.read.return_value = (
            b'{"service":"PRIVATE","counters":{"unsupported_operations":1}}'
        )
        self.assertIn("Unexpected status response", self.report())
        self.response.read.side_effect = TimeoutError("PRIVATE")
        self.assertIn("Status unavailable", self.report())
        self.assertEqual(self.connection.close.call_count, 3)
        self.session.panel_port = 12345
        self.assertIn("Status unavailable", self.report())
        self.assertEqual(self.http.call_count, 3)

    def test_stopped_profile_checks_expiration_and_sizes_without_connecting(self):
        s = self.session
        s.client_version = "3.58.0"
        self.install()
        s.workers["game"].poll.return_value = 1
        (s.content / "installers/PRIVATE.apk").unlink()
        (s.content / "reference/guild_raid_entry_catalog.json").write_bytes(b"")
        s.cert.mkdir()
        (s.cert / "ca.pem").touch()
        (s.cert / "localhost-cert.pem").touch()
        with patch.object(diagnostics, "_expires_at", side_effect=[0, 10**12]):
            text = self.report("Global")
        for value in (
            "Platform: Windows",
            "Game: 3.58.0 (433)",
            "Backend: Exited",
            "Root CA: Expired",
            "Server certificate: Not expired",
            "Catalogs: Missing",
            "Imported APKs: Missing",
        ):
            self.assertIn(value, text)
        # Match the launcher worker boundary. A malformed PEM can leave an OpenSSL
        # error on the current thread that would interfere with later TLS tests.
        with ThreadPoolExecutor(max_workers=1) as worker:
            self.assertIn("Root CA: Unreadable", worker.submit(self.report, "Global").result())
        self.http.assert_not_called()
