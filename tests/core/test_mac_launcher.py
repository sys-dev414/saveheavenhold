# SPDX-License-Identifier: Apache-2.0
"""Source-level Mac launcher checks. Never contact MuMu or the release server."""

import hashlib
import importlib.util
import io
import json
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from guardian_tales.content.versions import CLIENTS, client_identity
from guardian_tales.launcher.profiles import profile_path
from guardian_tales.launcher.startup import SessionIssue
from guardian_tales.launcher.updates import Release

MAC = Path(__file__).resolve().parents[2] / "experiments" / "macos-launcher"


def load_source(name):
    # The .app has standalone modules. Keep its "session" out of the global import path.
    spec = importlib.util.spec_from_file_location("mac_" + name, MAC / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mac = load_source("session")
updater = load_source("mac_updates")


class MacSessionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.device = Mock(serial="127.0.0.1:16448")
        self.device.identity.return_value = "test-instance"
        self.http = self.enterContext(patch.object(mac, "HTTPConnection"))
        self.ports = self.enterContext(patch.object(mac, "require_free_ports"))
        self.enterContext(patch.object(mac, "content_status", return_value=True))
        services = self.enterContext(patch.object(mac, "active_services"))
        services.side_effect = lambda name, path: [({"game": 10100, "cdn": 18081}[name],)]
        self.processes = {}

    def prepare(self, version="3.59.0"):
        label = "KR" if CLIENTS[version].distribution.region == "kr" else "Global"
        session = mac.MacSession(profile_path(self.home, "Global", label))
        session.content.mkdir(parents=True, exist_ok=True)
        session.state.mkdir(parents=True, exist_ok=True)
        session.logs.mkdir(exist_ok=True)
        (session.state / "server.sqlite3").write_text(label)
        (session.content / "content-manifest.json").write_text(
            json.dumps({"client": client_identity(version)})
        )
        session.prepare_cert = Mock()

        def spawn(name, args):
            process = Mock()
            process.poll.return_value = None
            session.workers[name] = process
            self.processes[name] = process
            if name == "bridge":
                (session.logs / "bridge.log").write_text("MAC PLAY SESSION READY: test\n")

        session.spawn = Mock(side_effect=spawn)
        session.wait_for = lambda condition, deadline: self.assertTrue(condition())
        self.health(version)
        return session

    def health(self, version, imported=True):
        body = {
            "service": f"Guardian Tales {version} local",
            "imported_account": imported,
            "counters": {"handshakes": 7},
        }
        response = io.BytesIO(json.dumps(body).encode())
        response.status = 200
        self.http.return_value.getresponse.return_value = response

    def start(self, session):
        session.start_mumu("adb", self.device.serial, Mock(), device=self.device)

    @unittest.skipUnless(sys.platform in ("win32", "darwin"), "Desktop launcher Tk runtime")
    def test_mac_import_confirmation_runs_on_the_ui_thread_without_opening_a_window(self):
        import queue
        import threading

        with patch.dict(sys.modules, {"session": mac, "mac_updates": updater}):
            preview = load_source("preview")
        launcher = preview.Preview.__new__(preview.Preview)
        launcher.session = mac.MacSession(self.home)
        launcher.observed_device = None
        launcher.events = queue.Queue()
        launcher.observations = queue.SimpleQueue()
        launcher.root = Mock()
        launcher.busy, launcher.closing = True, False
        confirm = launcher.save_confirmation("KR", "3.59.0")
        replies = []
        calls = []

        def decline(*args, **kwargs):
            calls.append(threading.current_thread())
            return False

        with patch.object(preview.messagebox, "askyesno", side_effect=decline) as ask:
            worker = threading.Thread(
                target=lambda: replies.append(confirm("Global", "3.58.0")), daemon=True
            )
            worker.start()
            event = launcher.events.get(timeout=5)
            ask.assert_not_called()
            launcher.events.put(event)
            launcher.poll()
            worker.join(timeout=5)
            self.assertEqual(replies, [False])
            self.assertEqual(calls, [threading.main_thread()])
            self.assertIn("Global 3.58.0 into KR 3.59.0", ask.call_args.args[1])
            self.assertTrue(launcher.busy)

    def test_each_client_uses_its_profile_package_and_matching_bridge(self):
        for version, client in CLIENTS.items():
            with self.subTest(version=version):
                session = self.prepare(version)
                korean = client.distribution.region == "kr"
                local = (self.home / "regions/KR" if korean else self.home) / "local"
                cert = local / ("client-tls-kr" if korean else "client-tls")
                refs = local / "client-data/reference"
                self.start(session)
                self.device.inspect.assert_called_with(version)
                self.ports.assert_called_with((10100, 10500, 17657, 17658, 18081))
                self.http.assert_called_with("127.0.0.1", 17657, timeout=2)
                self.http.return_value.close.assert_called()
                self.assertEqual(session.panel_port, 17658)
                self.assertEqual(session.initial_counters, {"handshakes": 7})
                commands = dict(c.args for c in session.spawn.call_args_list)
                self.assertEqual(list(commands), ["game", "cdn", "bridge"])
                for name, options in {
                    "game": {
                        "--data-dir": local / "state",
                        "--cert-dir": cert,
                        "--reference-dir": refs,
                        "--raid-panel-port": 17658,
                    },
                    "cdn": {"--reference-dir": refs, "--port": 18081},
                    "bridge": {
                        "--client-version": version,
                        "--cert-dir": cert,
                        "--cdn-port": 18081,
                        "--session-dir": local / "android-bridge",
                        "--expected-identity": "test-instance",
                    },
                }.items():
                    args = commands[name]
                    for flag, value in options.items():
                        self.assertEqual(args[args.index(flag) + 1], value, flag)
                self.assertEqual(commands["bridge"][:3], ["android-bridge", "mac", "play"])
                component = client.distribution.package + "/.Main"
                self.device.call.side_effect = [component.encode(), b"Status: ok"]
                session.open_game()
                self.assertEqual(self.device.call.call_args.args[-2:], ("-n", component))
                session.stop()
                self.assertFalse(session.workers)
                self.assertIsNone(session.game_device)
                self.assertIsNone(session.panel_port)

    def test_wrong_region_or_missing_import_stops_before_bridge(self):
        for version, imported, reason in (
            ("3.58.0", True, "another service"),
            ("3.59.0", False, "imported account"),
        ):
            with self.subTest(version=version):
                session = self.prepare()
                self.health(version, imported)
                with self.assertRaisesRegex(ValueError, reason):
                    self.start(session)
                self.assertEqual([c.args[0] for c in session.spawn.call_args_list], ["game", "cdn"])
                self.assertFalse(session.workers)
                self.assertIsNone(session.panel_port)
                self.assertIsNone(session.game_device)
                self.http.return_value.close.assert_called()
                self.device.call.assert_not_called()

    def test_failed_bridge_start_rolls_back_and_can_retry(self):
        session = self.prepare()
        with patch.object(session, "wait_for", side_effect=[None, None, TimeoutError()]):
            with self.assertRaisesRegex(SessionIssue, "bridge did not become ready"):
                self.start(session)
        self.assertFalse(session.workers)
        self.assertIsNone(session.game_device)
        self.assertIsNone(session.panel_port)
        for name in ("bridge", "cdn", "game"):
            self.processes[name].wait.assert_called_once()
        self.health("3.59.0")
        self.start(session)
        self.assertIs(session.game_device, self.device)
        session.stop()

    def test_split_install_targets_only_the_selected_package(self):
        self.device.server = ["adb"]
        self.device.transport = "7"
        apks = ["base.apk", "arm64.apk"]
        for version, client in CLIENTS.items():
            package = client.distribution.package
            with (
                self.subTest(version=version),
                patch.object(mac, "inspect_apks") as inspect,
                patch.object(mac.subprocess, "run") as run,
            ):
                # A similar package name must not trigger an in-place update.
                self.device.call.return_value = f"package:{package}.other\n".encode()
                run.return_value = subprocess.CompletedProcess([], 0, stdout="Success\n", stderr="")
                mac.install_game(
                    "adb", self.device.serial, apks, device=self.device, version=version
                )
                inspect.assert_called_once_with(apks, expected_version=version)
                self.assertEqual(
                    run.call_args.args[0],
                    ["adb", "-t", "7", "install-multiple", "--pkg", package, *apks],
                )
                self.device.inspect.assert_called_with(version)

    def test_wrong_apk_selection_stops_before_installation(self):
        self.device.call.return_value = b""
        with (
            patch.object(mac, "inspect_apks", side_effect=ValueError("wrong client")),
            patch.object(mac.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(ValueError, "wrong client"):
                mac.install_game(
                    "adb", self.device.serial, "base.apk", device=self.device, version="3.59.0"
                )
            run.assert_not_called()
            self.device.inspect.assert_not_called()

    def test_pending_forward_blocks_start_before_contacting_the_device(self):
        session = self.prepare()
        session.bridge.mkdir()
        record = session.bridge / "mac-forward.json"
        record.write_text("{}")
        with self.assertRaisesRegex(ValueError, "Restore"):
            self.start(session)
        self.assertTrue(session.needs_recovery())
        self.assertEqual(record.read_text(), "{}")
        self.device.inspect.assert_not_called()
        session.prepare_cert.assert_not_called()
        session.spawn.assert_not_called()


class MacUpdateTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.app = self.home / updater.APP_NAME
        self.original = self.make_app(self.app, "1.4", 10)
        self.release = Release(11, "unused", 0, "", "1.4.0")

    def make_app(self, app, version, build):
        info = plistlib.loads((MAC / "Info.plist").read_bytes())
        info.update(CFBundleShortVersionString=version, GTReleaseBuild=build)
        path = app / "Contents/Info.plist"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(info))
        return path.read_bytes()

    def test_upgrade_from_143_rejects_corruption_then_updates_without_touching_profiles(self):
        self.make_app(self.app, "1.4.3", 53)
        home = self.home / "Player data"
        for label in ("Global", "KR"):
            folder = profile_path(home, "Global", label)
            state = folder / "local/state"
            state.mkdir(parents=True)
            (state / "server.sqlite3").write_bytes(label.encode())
            (folder / "preview-settings.json").write_text("{}")
        (home / "launcher-region.json").write_text('{"base":"Global","active":"KR"}')
        before = {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}

        # Synthetic successor with a real ZIP and checksum. Only native operations
        # and the network are simulated in this portable test.
        info = plistlib.loads((self.app / "Contents/Info.plist").read_bytes())
        info.update(CFBundleShortVersionString="1.4.4", GTReleaseBuild=54, CFBundleVersion="54")
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr(updater.APP_NAME + "/Contents/Info.plist", plistlib.dumps(info))
        blob = data.getvalue()
        release = Release(54, "unused", len(blob), hashlib.sha256(blob).hexdigest(), "1.4.4")

        def run(command, **kwargs):
            if command[0] == "/usr/bin/ditto":
                with ZipFile(command[-2]) as archive:
                    archive.extract(updater.APP_NAME + "/Contents/Info.plist", command[-1])

        def exchange(old, new):
            old.rename(new.parent / "old.app")
            new.rename(old)

        with (
            patch.object(
                updater.updates, "urlopen", side_effect=[io.BytesIO(blob[:-1]), io.BytesIO(blob)]
            ),
            patch.object(updater.subprocess, "run", side_effect=run),
            patch.object(updater, "exchange", side_effect=exchange) as swap,
        ):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                updater.install(self.app, release, Mock())
            swap.assert_not_called()
            self.assertEqual(updater.installed_details(self.app), ("1.4.3", 53))
            updater.install(self.app, release, Mock())
            swap.assert_called_once()
        self.assertEqual(updater.installed_details(self.app), ("1.4.4", 54))
        self.assertFalse(updater.is_newer(self.app, release))
        self.assertFalse(list(self.home.glob(".gt-launcher-update-*")))
        self.assertEqual({p: p.read_bytes() for p in home.rglob("*") if p.is_file()}, before)

    def test_numeric_version_then_build_and_no_downgrade(self):
        for version, build, expected in (
            ("1.3.99", 999, False),
            ("1.4.0", 10, False),
            ("1.4.0", 11, True),
            ("1.10", 1, True),
        ):
            with self.subTest(version=version, build=build):
                release = Release(build, "unused", 0, "", version)
                self.assertEqual(updater.is_newer(self.app, release), expected)

    def test_only_exchange_after_signature_and_runtime_checks(self):
        def unpack(archive, staging):
            self.make_app(staging / updater.APP_NAME, "1.4.0", 11)

        def exchange(installed, staged):
            self.assertEqual(installed, self.app)
            self.assertEqual(updater.installed_details(staged), ("1.4.0", 11))
            self.assertEqual(run.call_count, 2)
            signature, runtime = run.call_args_list
            self.assertEqual(
                signature.args[0], ["/usr/bin/codesign", "--verify", "--deep", "--strict", staged]
            )
            self.assertEqual(
                runtime.args[0][0], staged / "Contents/Resources/runtime/bin/python3.11"
            )
            self.assertTrue(signature.kwargs["check"])
            self.assertTrue(runtime.kwargs["check"])

        with (
            patch.object(updater.updates, "download"),
            patch.object(updater, "unpack", side_effect=unpack),
            patch.object(updater, "exchange", side_effect=exchange) as swap,
            patch.object(updater.subprocess, "run") as run,
        ):
            updater.install(self.app, self.release, Mock())
            swap.assert_called_once()

    def test_failed_checks_preserve_installed_app_and_clean_staging(self):
        for build, fail_at in ((12, None), (11, "signature"), (11, "runtime")):
            with self.subTest(build=build, fail_at=fail_at):

                def unpack(archive, staging):
                    self.make_app(staging / updater.APP_NAME, "1.4.0", build)

                with (
                    patch.object(updater.updates, "download"),
                    patch.object(updater, "unpack", side_effect=unpack),
                    patch.object(updater, "exchange") as swap,
                    patch.object(updater.subprocess, "run") as run,
                ):
                    if fail_at:
                        error = subprocess.CalledProcessError(1, fail_at)
                        run.side_effect = [error] if fail_at == "signature" else [None, error]
                        with self.assertRaises(subprocess.CalledProcessError):
                            updater.install(self.app, self.release, Mock())
                        self.assertEqual(run.call_args_list[0].args[0][0], "/usr/bin/codesign")
                    else:
                        with self.assertRaisesRegex(ValueError, "does not match"):
                            updater.install(self.app, self.release, Mock())
                        run.assert_not_called()
                    swap.assert_not_called()
                self.assertEqual((self.app / "Contents/Info.plist").read_bytes(), self.original)
                self.assertEqual(list(self.home.iterdir()), [self.app])

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS ditto and renamex_np")
    def test_native_unpack_and_swap_of_temporary_bundles(self):
        archive = self.home / "fixture.zip"
        staging = self.home / "staging"
        staging.mkdir()
        info = plistlib.loads(self.original)
        info.update(CFBundleShortVersionString="1.4.0", GTReleaseBuild=11)
        with ZipFile(archive, "w") as bundle:
            bundle.writestr(updater.APP_NAME + "/Contents/Info.plist", plistlib.dumps(info))
        updater.unpack(archive, staging)
        other = staging / updater.APP_NAME
        updater.exchange(self.app, other)
        self.assertEqual(updater.installed_details(self.app), ("1.4.0", 11))
        self.assertEqual((other / "Contents/Info.plist").read_bytes(), self.original)
