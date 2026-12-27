# SPDX-License-Identifier: Apache-2.0

import gc
import hashlib
import io
import json
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import ExitStack, closing
from functools import partial
from pathlib import Path
from unittest.mock import Mock, patch

from guardian_tales.launcher import session as sessions
from guardian_tales.launcher import updates
from guardian_tales.launcher.session import PACKAGE, Session, SessionIssue, apk_files, install_apks
from guardian_tales.launcher.setup import (
    can_import_account,
    export_account,
    import_account,
    install_content,
)
from guardian_tales.runtime.state_lock import StateLock


@unittest.skipUnless(sys.platform == "win32", "Windows launcher UI")
class LauncherViewTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        # Release Tk reference cycles on the UI thread before later tests start workers.
        gc.collect()

    def test_second_launch_raises_only_the_locked_profile_and_keeps_its_lock(self):
        from guardian_tales.launcher import ui

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        first = Mock()
        first.state.return_value = "iconic"
        first.grab_current.return_value = None
        second = Mock()
        with (
            ui.activation_event(home) as active,
            ui.activation_event(home / "different") as unrelated,
            StateLock(home, filename=".launcher.lock"),
            patch.object(ui, "Launcher") as create,
            patch.object(ui.messagebox, "showinfo") as info,
        ):
            self.assertEqual(ui.run_profile(second, home), 0)
            second.destroy.assert_called_once()
            info.assert_not_called()
            create.assert_not_called()
            ui.poll_activation(first, unrelated)
            first.lift.assert_not_called()
            ui.poll_activation(first, active)
            first.deiconify.assert_called_once()
            first.lift.assert_called_once()
            first.focus_force.assert_called_once()
            ui.poll_activation(first, active)
            first.lift.assert_called_once()
            with self.assertRaisesRegex(RuntimeError, "in use"):
                StateLock(home, filename=".launcher.lock").acquire()
        with StateLock(home, filename=".launcher.lock"):
            pass

    def test_unresponsive_legacy_profile_and_backend_errors_are_distinct(self):
        from guardian_tales.launcher import ui

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (
            StateLock(home, filename=".launcher.lock"),
            patch.object(ui.messagebox, "showinfo") as info,
        ):
            self.assertEqual(ui.run_profile(Mock(), home), 0)
            self.assertIn("Alt+Tab", info.call_args.args[1])
        with patch.object(ui, "Launcher", side_effect=RuntimeError("backend error")):
            with self.assertRaisesRegex(RuntimeError, "backend error"):
                ui.run_profile(Mock(), home)

    def empty_launcher(self, profile=None):
        import tkinter as tk

        from guardian_tales.launcher.ui import Launcher

        profile = profile or Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = tk.Tk()
        root.withdraw()

        def close_window():
            for event in root.tk.splitlist(root.tk.call("after", "info")):
                root.after_cancel(event)
            root.destroy()

        self.addCleanup(close_window)
        self.enterContext(patch.object(Launcher, "detect"))
        self.enterContext(patch("threading.Thread.start", lambda thread: thread.run()))
        return Launcher(root, profile)

    def apk_update_launcher(self, *, korean=False):
        ui = self.empty_launcher()
        if korean:
            ui.switch_region("KR")
        self.enterContext(
            patch("guardian_tales.launcher.ui.content_status", return_value="verified")
        )
        ui.session.content.mkdir(parents=True)
        (ui.session.content / "content-manifest.json").write_text(
            json.dumps({"client": {"version": "3.58.0", "version_code": 433}})
        )
        ui.session.state.mkdir()
        (ui.session.state / "server.sqlite3").touch()
        target = (7, "Test Instance")
        label = f"MuMu {target[0]} · {target[1]}"
        ui.choices[label] = target
        ui.target.set(label)
        ui.settings["confirmed"] = list(target)
        ui.render()
        return ui, target

    def test_diagnostics_copy_during_play_preserves_feedback_and_task(self):
        ui, _ = self.apk_update_launcher()
        ui.show_issue(SessionIssue("PRIVATE emulator path", "Refresh MuMu"))
        ui.session.workers["game"] = Mock()
        ui.session.workers["game"].poll.return_value = None
        ui.busy = True
        ui.render()
        with (
            patch.object(ui.root, "clipboard_clear") as clear,
            patch.object(ui.root, "clipboard_append") as append,
            patch.object(ui.feedback, "set") as feedback,
        ):
            ui.diagnostics_button.invoke()
            append.assert_not_called()
            ui.poll()
            clear.assert_called_once_with()
            append.assert_called_once()
            text = append.call_args.args[0]
            self.assertIn("Platform: Windows", text)
            # A worker with no registered panel cannot confirm a live game service.
            self.assertIn("Backend process: Running", text)
            self.assertIn("Backend: Status unavailable", text)
            self.assertIn("Emulator connection", text)
            self.assertNotIn("PRIVATE", text)
            self.assertNotIn("Test Instance", text)
            self.assertEqual(ui.diagnostics_button.cget("text"), "Copied!")
            feedback.assert_not_called()
            self.assertTrue(ui.busy)

    def test_diagnostics_discarded_after_region_change_or_copy_failure(self):
        import tkinter as tk

        ui = self.empty_launcher()
        ui.show_issue(SessionIssue("PRIVATE", "Retry"))
        with (
            patch.object(ui.root, "clipboard_clear") as clear,
            patch.object(ui.root, "clipboard_append") as append,
        ):
            ui.diagnostics_button.invoke()
            ui.switch_region("KR")
            ui.poll()
            self.assertIsNone(ui.last_issue)
            clear.assert_not_called()
            append.assert_not_called()
            clear.side_effect = tk.TclError("PRIVATE")
            ui.diagnostics_button.invoke()
            ui.poll()
            append.assert_not_called()
            self.assertEqual(ui.diagnostics_button.cget("text"), "Copy failed")
            self.assertFalse(ui.busy)

    def test_failed_window_close_keeps_controls_locked_until_stop_is_retried(self):
        ui, _ = self.apk_update_launcher()
        process = ui.session.workers["bridge"] = Mock(stdin=io.BytesIO())
        process.wait.side_effect = [subprocess.TimeoutExpired("bridge", 180), 0]
        process.poll.return_value = None
        ui.session.panel_port = 17658
        ui.close()
        ui.poll()
        self.assertFalse(ui.closing)
        self.assertIn("Stop pending", ui.status_label.cget("text"))
        self.assertEqual(ui.play_status.action.cget("text"), "Retry stop")
        self.assertTrue(ui.start_button.instate(["disabled"]))
        self.assertTrue(ui.open_button.instate(["disabled"]))
        self.assertTrue(ui.stop_button.instate(["!disabled"]))
        ui.switch_region("KR")
        self.assertEqual(ui.region, "Global")
        ui.play_status.action.invoke()
        ui.poll()
        self.assertFalse(ui.session.workers)
        self.assertTrue(ui.start_button.instate(["!disabled"]))
        self.assertIn("Session stopped", ui.play_status.label.cget("text"))

    def test_unreadable_recovery_record_does_not_break_render_or_switch_profiles(self):
        ui, _ = self.apk_update_launcher()
        ui.session.bridge.mkdir()
        record = ui.session.bridge / "session.json"
        record.write_text("{")
        ui.session.workers["bridge"] = Mock(stdin=io.BytesIO())
        ui.stop()
        ui.poll()
        self.assertFalse(ui.session.workers)
        self.assertIn("Recovery needed", ui.status_label.cget("text"))
        self.assertEqual(ui.play_status.action.cget("text"), "Open data folder")
        ui.switch_region("KR")
        self.assertEqual(ui.region, "Global")
        self.assertEqual(record.read_text(), "{")

    def test_profiles_keep_global_paths_and_reject_switching_active_sessions(self):
        ui, target = self.apk_update_launcher()
        original = ui.session.profile
        ui.remember()
        save = original / "local/state/server.sqlite3"
        save.write_bytes(b"global")
        with patch.object(ui, "detect"):
            ui.busy = True
            ui.switch_region("KR")
            ui.busy = False
            ui.session.workers["game"] = object()
            ui.switch_region("KR")
            ui.session.workers.clear()
            with patch.object(ui.session, "bridge_record", return_value={"active": True}):
                ui.switch_region("KR")
            self.assertEqual(ui.region, "Global")
            ui.switch_region("KR")
            self.assertEqual(ui.session.profile, original / "regions/KR")
            self.assertFalse(ui.session.state.exists())
            self.assertFalse(ui.settings)
            self.assertIsNone(ui.selection())
            self.assertEqual(ui.session.cert.name, "client-tls-kr")
            ui.session.state.mkdir(parents=True)
            (ui.session.state / "server.sqlite3").write_bytes(b"kr")
            ui.switch_region("Global")
            self.assertEqual(ui.session.profile, original)
            self.assertEqual(ui.settings["confirmed"], list(target))
            self.assertEqual(save.read_bytes(), b"global")
            self.assertEqual(ui.session.cert.name, "client-tls")
            ui.switch_region("KR")
            self.assertEqual((ui.session.state / "server.sqlite3").read_bytes(), b"kr")
            self.assertEqual(json.loads(ui.region_file.read_text())["active"], "KR")

    def test_kr_profile_uses_installed_version_and_keeps_repair_available(self):
        from guardian_tales.content import versions

        ui = self.empty_launcher()
        content = ui.profile_path("KR") / "local/client-data"
        content.mkdir(parents=True)
        manifest = content / "content-manifest.json"
        manifest.write_text("{")
        session, _, _ = ui.load_profile("KR")
        self.assertEqual(session.cert.name, "client-tls-kr")
        build = versions.ClientBuild(999, versions.KOREA, "00012")
        with patch.dict(versions.CLIENTS, {"9.99.0": build}):
            manifest.write_text(json.dumps({"client": versions.client_identity("9.99.0")}))
            session, _, _ = ui.load_profile("KR")
            self.assertEqual(session.client_version, "9.99.0")
            self.assertEqual(session.cert.name, "client-tls-kr")

    def test_packaged_windows_launcher_still_offers_the_upstream_updater(self):
        from guardian_tales.launcher.ui import Launcher

        package = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(sys, "executable", str(package / "Application/python.exe")):
            self.assertIsNone(Launcher.update_package(None))
            (package / updates.STAMP).parent.mkdir()
            (package / updates.STAMP).touch()
            (package / "Launcher.exe").touch()
            self.assertEqual(Launcher.update_package(None), package.resolve())

    def test_korean_profile_shows_version_and_requires_its_own_dedicated_target(self):
        from guardian_tales.launcher import ui as view

        ui, target = self.apk_update_launcher(korean=True)
        (ui.session.content / "content-manifest.json").write_text(
            json.dumps({"client": {"version": "3.59.0", "version_code": 435, "region": "kr"}})
        )
        ui.render()
        self.assertIn("KR 3.59.0", ui.files_ready["text"])
        with (
            patch.object(ui.session, "start") as start,
            patch.object(view.messagebox, "askokcancel", side_effect=[False, True]) as confirm,
        ):
            ui.start()
            self.assertIn("KR 3.59.0", confirm.call_args.args[1])
            start.assert_not_called()
            ui.start()
            ui.poll()
            self.assertEqual(ui.settings["confirmed_kr"], list(target))
            self.assertEqual(start.call_args.args[1], target)

    def test_korean_setup_cannot_install_or_start_from_an_incomplete_profile(self):
        from guardian_tales.launcher import ui as view

        ui, _ = self.apk_update_launcher(korean=True)
        manifest = ui.session.content / "content-manifest.json"
        manifest.write_text(json.dumps({"client": {"version": "3.59.0", "version_code": 435}}))
        (ui.session.state / "server.sqlite3").unlink()
        with (
            patch.object(ui.session, "start") as start,
            patch.object(view, "install_apks") as install,
            patch.object(view.messagebox, "askyesno", return_value=False) as confirm,
            patch.object(view.messagebox, "askokcancel") as play,
            patch.object(view.filedialog, "askopenfilenames") as pick,
        ):
            ui.render()
            self.assertTrue(ui.start_button.instate(["disabled"]))
            ui.start_button.invoke()
            ui.apk.invoke()
            ui.poll()
            self.assertIn("KR 3.59.0", confirm.call_args.args[1])
            with patch.object(view, "content_status", return_value=None):
                ui.render()
                self.assertTrue(ui.apk.instate(["disabled"]))
            start.assert_not_called()
            play.assert_not_called()
            pick.assert_not_called()
            install.assert_not_called()

    def test_launcher_preview_waits_for_confirmation_even_for_a_same_version_rebuild(self):
        from guardian_tales.launcher.ui import UpdatePreview

        ui, _ = self.apk_update_launcher()
        ui.package = ui.session.content
        (ui.package / updates.STAMP).parent.mkdir()
        (ui.package / updates.STAMP).write_text("20")
        (ui.package / updates.VERSION_STAMP).write_text("1.3.5")
        release = updates.Release(21, "unused", 1048576, "", "1.3.5", "Better profiles")

        def preview():
            ui.check_updates()
            ui.poll()
            return next(w for w in ui.root.winfo_children() if isinstance(w, UpdatePreview))

        with (
            patch.object(updates, "latest_release", return_value=release),
            patch.object(updates, "install") as install,
            patch.object(ui, "restart_after_update") as restart,
        ):
            dialog = preview()
            self.assertEqual(dialog.notes.get("1.0", "end-1c"), release.notes)
            labels = [
                str(w["text"])
                for frame in dialog.winfo_children()
                for w in frame.winfo_children()
                if w.winfo_class() == "Label"
            ]
            self.assertIn("1.3.5   ·   Build 20", labels)
            self.assertIn("1.3.5   ·   Build 21", labels)
            dialog.cancel.invoke()
            dialog = preview()
            install.assert_not_called()
            dialog.confirm.invoke()
            ui.poll()
            install.assert_called_once_with(ui.package, release, ui.report)
            restart.assert_called_once()

    def test_current_build_notes_can_be_read_without_offering_an_install(self):
        from guardian_tales.launcher.ui import UpdatePreview

        ui, _ = self.apk_update_launcher()
        ui.package = ui.session.content
        (ui.package / updates.STAMP).parent.mkdir()
        (ui.package / updates.STAMP).write_text("20")
        release = updates.Release(20, "unused", 1048576, "", notes="New profiles")
        with patch.object(updates, "latest_release", return_value=release):
            ui.check_updates()
            ui.poll()
            self.assertEqual(ui.feedback.action.cget("text"), "What's new")
            ui.feedback.action.invoke()
            dialog = next(w for w in ui.root.winfo_children() if isinstance(w, UpdatePreview))
            self.assertIsNone(dialog.confirm)
            self.assertEqual(dialog.notes.get("1.0", "end-1c"), release.notes)
            dialog.cancel.invoke()

    def test_play_confirms_an_in_place_update_and_resumes_with_the_imported_apks(self):
        from guardian_tales.launcher import ui as view

        ui, target = self.apk_update_launcher()
        (ui.session.content / "installers").mkdir()
        retained = ["imported/base.apk", "imported/arm64.apk"]
        upgrade = sessions.GameUpdateRequired("3.57.0", "3.58.0")
        with (
            patch.object(ui.session, "start", side_effect=[upgrade, upgrade, None]) as start,
            patch.object(view, "imported_apks", return_value=retained),
            patch.object(view.filedialog, "askopenfilenames") as pick,
            patch.object(view.messagebox, "askyesno", side_effect=[False, True]) as confirm,
            patch.object(view, "install_apks", return_value="Updated") as install,
        ):
            ui.start_button.invoke()
            ui.poll()
            confirm.assert_called_once()
            for detail in (target[1], "3.57.0", "3.58.0"):
                self.assertIn(detail, confirm.call_args.args[1])
            self.assertEqual(start.call_count, 1)
            install.assert_not_called()
            ui.start_button.invoke()
            ui.poll()
            self.assertEqual(confirm.call_count, 2)
            pick.assert_not_called()
            install.assert_called_once_with(
                ui.cli, target, retained, version="3.58.0", allow_update=True
            )
            self.assertEqual(start.call_count, 3)
            self.assertEqual(start.call_args.args[1], target)
            self.assertTrue(start.call_args.kwargs["launch_game"])

    def test_install_button_reuses_imported_apks_or_offers_a_picker_for_a_prepared_pack(self):
        from guardian_tales.launcher import ui as view

        ui, target = self.apk_update_launcher()
        retained = ["imported/base.apk", "imported/arm64.apk"]
        selected = ("download/base.apk", "download/arm64.apk")
        with (
            patch.object(ui.session, "start") as start,
            patch.object(view, "imported_apks", return_value=retained),
            patch.object(view.filedialog, "askopenfilenames", return_value=selected) as pick,
            patch.object(view.messagebox, "askyesno", return_value=True),
            patch.object(view, "install_apks", return_value="Updated") as install,
        ):
            ui.apk.invoke()
            ui.poll()
            pick.assert_called_once()
            install.assert_called_once_with(
                ui.cli, target, selected, version="3.58.0", allow_update=True
            )
            (ui.session.content / "installers").mkdir()
            ui.apk.invoke()
            ui.poll()
            self.assertEqual(pick.call_count, 1)
            install.assert_called_with(
                ui.cli, target, retained, version="3.58.0", allow_update=True
            )
            start.assert_not_called()

    def test_compact_region_and_long_destination_keep_the_selected_instance(self):
        ui, target = self.apk_update_launcher()
        name = "A dedicated emulator with a long name " * 3
        ui.choices[ui.target.get()] = (target[0], name)
        with patch.object(ui, "installed", return_value=True):
            ui.root.attributes("-alpha", 0)
            ui.root.deiconify()
            ui.render()
            ui.root.update_idletasks()
            self.assertEqual(ui.region_button["text"], "Global")
            self.assertLess(ui.region_button.winfo_height(), ui.selector.winfo_height())
            self.assertLess(ui.region_button.winfo_rootx(), ui.status_label.winfo_rootx())
            self.assertTrue(ui.selector["text"].endswith("…"))
            self.assertEqual(ui.selection(), (target[0], name))
            ui.session.workers["game"] = object()
            ui.render()
            self.assertTrue(ui.region_button.instate(["disabled"]))
            ui.session.workers.clear()
            ui.render()
            self.assertFalse(ui.region_button.instate(["disabled"]))

    def test_failed_region_write_keeps_the_current_session_and_selection(self):
        ui = self.empty_launcher()
        ui.switch_region("KR")
        session = ui.session
        marker = ui.region_file.read_bytes()
        with (
            patch.object(Path, "replace", side_effect=PermissionError("read-only profile")),
            patch("guardian_tales.launcher.ui.messagebox.showerror") as error,
        ):
            ui.switch_region("Global")
        error.assert_called_once_with("Change region", "read-only profile", parent=ui.root)
        self.assertIs(ui.session, session)
        self.assertEqual(ui.region, "KR")
        self.assertEqual(ui.region_file.read_bytes(), marker)

    def test_auto_region_only_shows_switcher_for_two_verified_installs(self):
        from guardian_tales.content.versions import client_identity

        for first, second in (("3.58.0", "3.59.0"), ("3.59.0", "3.58.0")):
            with self.subTest(first=first):
                ui = self.empty_launcher()
                self.assertFalse(ui.region_button.winfo_manager())
                dump = ui.home / "dump"
                (dump / "static_data").mkdir(parents=True)
                (dump / "Android.index").touch()
                version_file = dump / "assetbundle-version"

                def install(folder, apks, content, *, progress, replace, expected_kr):
                    version = version_file.read_text()
                    self.assertEqual(expected_kr, version == "3.59.0")
                    self.assertEqual(replace, content.exists())
                    (content / "reference").mkdir(parents=True, exist_ok=True)
                    (content / "reference/static_data_get.bin").touch()
                    (content / "manifest.json").touch()
                    (content / "content-manifest.json").write_text(
                        json.dumps({"client": client_identity(version)})
                    )
                    (content / "import-report.json").write_text(
                        json.dumps({"result": "PASS", "content_id": "test"})
                    )
                    return {}

                with patch("guardian_tales.launcher.ui.install_dump", side_effect=install):
                    for index, version in enumerate((first, second)):
                        version_file.write_text(version)
                        ui.import_files(dump, apks=("base.apk",), replace=bool(index))
                        ui.poll()
                        self.assertEqual(ui.client_version, version)
                        self.assertEqual(bool(ui.region_button.winfo_manager()), bool(index))
                        self.assertIn(version, ui.files_ready["text"])
                        ui.session.state.mkdir()
                        (ui.session.state / "server.sqlite3").write_text(version)
                    ui.switch_region("Global")
                    original = ui.session.profile
                    version_file.write_text("3.57.0")
                    ui.import_files(dump, apks=("base.apk",), replace=True)
                    ui.poll()
                    self.assertEqual(ui.session.profile, original)
                    self.assertEqual(ui.client_version, "3.57.0")
                    self.assertEqual((ui.session.state / "server.sqlite3").read_text(), "3.58.0")
                    ui.switch_region("KR")
                    self.assertEqual((ui.session.state / "server.sqlite3").read_text(), "3.59.0")
                    # Restart while both installs are valid, then round-trip the saved selection.
                    reopened = self.empty_launcher(ui.home)
                    self.assertEqual(reopened.region, "KR")
                    self.assertEqual(reopened.session.profile, ui.session.profile)
                    self.assertTrue(reopened.region_button.winfo_manager())
                    reopened.switch_region("Global")
                    self.assertEqual(reopened.session.profile, original)
                    self.assertEqual(reopened.client_version, "3.57.0")
                    reopened.switch_region("KR")
                    self.assertEqual(reopened.client_version, "3.59.0")
                    (ui.session.content / "import-report.json").unlink()
                    ui.render()
                    self.assertFalse(ui.region_button.winfo_manager())
                    reopened = self.empty_launcher(ui.home)
                    self.assertEqual(reopened.region, "Global")
                    self.assertFalse(reopened.region_button.winfo_manager())
                    self.assertEqual(reopened.change_menu.entrycget(2, "label"), "Open KR repair")
                    reopened.change_menu.invoke(2)
                    self.assertEqual(reopened.region, "KR")
                    self.assertEqual(reopened.change_button["text"], "Repair game files")
                    self.assertEqual(reopened.verify_button.winfo_manager(), "pack")
                    with patch(
                        "guardian_tales.launcher.ui.verify_installation",
                        return_value={"repaired": True, "resource_files": 2, "reference_files": 3},
                    ) as verify:
                        reopened.verify_button.invoke()
                        reopened.poll()
                        verify.assert_called_once_with(
                            reopened.session.content,
                            expected_kr=True,
                            progress=reopened.report_progress,
                        )

    def test_export_uses_active_kr_profile_and_keeps_drive_filename_pattern(self):
        from guardian_tales.launcher import setup

        ui = self.empty_launcher()
        ui.switch_region("KR")
        content = ui.session.content
        (content / "reference").mkdir(parents=True)
        (content / "reference/static_data_get.bin").touch()
        (content / "manifest.json").touch()
        (content / "content-manifest.json").write_text('{"client":{"version":"3.59.0"}}')
        (content / "import-report.json").write_text('{"result":"PASS","content_id":"test"}')
        ui.session.state.mkdir()
        with closing(sqlite3.connect(ui.session.state / "server.sqlite3")) as db:
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO imported_account VALUES (1)")
            db.commit()
        ui.render()
        with patch(
            "guardian_tales.launcher.dialogs.filedialog.asksaveasfilename",
            side_effect=lambda **opts: str(ui.home / opts["initialfile"]),
        ):
            ui.export_button.invoke()
            ui.poll()
        _, saves = setup.discover_drive_files(ui.home)
        self.assertEqual(len(saves), 1)
        self.assertTrue(saves[0].name.startswith("guardian-tales-save-import-KR-3.59.0-"))
        with zipfile.ZipFile(saves[0]) as bundle:
            self.assertEqual(json.loads(bundle.read("save-info.json"))["region"], "KR")

    def test_save_import_warns_both_ways_and_only_copies_after_confirmation(self):
        for origin, version, target in (("KR", "3.59.0", "Global"), ("Global", "3.58.0", "KR")):
            with self.subTest(origin=origin):
                ui = self.empty_launcher()
                ui.switch_region(target)
                state = ui.session.state
                state.mkdir(parents=True)
                ui.render()
                self.assertEqual(ui.save_button.winfo_manager(), "pack")
                source = ui.home / "source"
                source.mkdir()
                with closing(sqlite3.connect(source / "server.sqlite3")) as db:
                    db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
                    db.execute("INSERT INTO imported_account VALUES (1)")
                    db.commit()
                path = ui.home / "renamed.zip"
                export_account(source, path, region=origin, version=version)
                original = path.read_bytes()
                with (
                    patch(
                        "guardian_tales.launcher.ui.filedialog.askopenfilename",
                        return_value=str(path),
                    ),
                    patch(
                        "guardian_tales.launcher.dialogs.messagebox.askyesno",
                        side_effect=[False, True],
                    ) as ask,
                ):
                    ui.save_button.invoke()
                    ui.poll()
                    self.assertIn(f"{origin} {version} into {target}", ask.call_args.args[1])
                    if target == "Global":
                        self.assertIn("may not start", ask.call_args.args[1])
                    self.assertEqual(ask.call_args.kwargs["default"], "no")
                    self.assertEqual(ui.region, target)
                    self.assertIn("cancelled", ui.account_status.label["text"])
                    self.assertEqual(list(state.iterdir()), [])
                    self.assertIsNone(ui.last_issue)
                    ui.save_button.invoke()
                    ui.poll()
                    self.assertEqual(ask.call_count, 2)
                    self.assertEqual(ui.region, target)
                    self.assertTrue((state / "server.sqlite3").is_file())
                    self.assertEqual(path.read_bytes(), original)
                    self.assertFalse(ui.save_button.winfo_manager())

    def test_drive_uses_detected_target_and_prevents_unexpected_cross_profile_restore(self):
        ui = self.empty_launcher()
        content = ui.profile_path("KR") / "local/client-data"
        (content / "reference").mkdir(parents=True)
        (content / "reference/static_data_get.bin").touch()
        (content / "manifest.json").touch()
        manifest = content / "content-manifest.json"
        manifest.write_text('{"client":{"version":"3.59.0"}}')
        (content / "import-report.json").write_text('{"result":"PASS","content_id":"test"}')
        source = ui.home / "source"
        source.mkdir()
        with closing(sqlite3.connect(source / "server.sqlite3")) as db:
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO imported_account VALUES (1)")
            db.commit()
        path = source / "guardian-tales-save-import-Global.zip"
        export_account(source, path, region="Global", version="3.58.0")
        with patch(
            "guardian_tales.launcher.dialogs.messagebox.askyesno", return_value=False
        ) as ask:
            ui.import_files(manifest, save=path)
            ui.poll()
            ask.assert_called_once()
            self.assertIn("Global 3.58.0 into KR 3.59.0", ask.call_args.args[1])
            self.assertFalse((content.parent / "state").exists())
            self.assertFalse(ui.session.state.exists())
            self.assertEqual(ui.region, "Global")
            # The same ZIP in its own region needs no warning.
            ui.import_save(path)
            ui.poll()
            ask.assert_called_once()
            self.assertTrue((ui.session.state / "server.sqlite3").is_file())

    def test_failed_or_cancelled_kr_import_keeps_the_existing_profile(self):
        ui = self.empty_launcher()
        manifest = ui.home / "content-manifest.json"
        manifest.write_text(json.dumps({"client": {"version": "3.59.0", "region": "kr"}}))
        with patch(
            "guardian_tales.launcher.ui.install_content", side_effect=ValueError("Invalid archive")
        ) as install:
            ui.import_files(manifest)
            ui.poll()
            self.assertEqual(install.call_args.args[1], ui.home / "regions/KR/local/client-data")
            self.assertTrue(install.call_args.kwargs["expected_kr"])
            self.assertFalse(install.call_args.kwargs["replace"])
            self.assertIn("Invalid archive", ui.files_status.label["text"])
            with patch("guardian_tales.launcher.ui.filedialog.askopenfilename", return_value=""):
                ui.pick_content()
            install.assert_called_once()
        self.assertFalse(ui.region_file.exists())
        self.assertEqual(ui.region, "Global")
        self.assertFalse(ui.region_button.winfo_manager())

    def test_game_file_pickers_install_or_replace_the_selected_content(self):
        import tkinter as tk

        from guardian_tales.launcher.ui import Launcher

        with tempfile.TemporaryDirectory() as temp, patch.object(Launcher, "detect"):
            root = tk.Tk()
            root.withdraw()
            try:
                ui = Launcher(root, Path(temp))
                self.assertEqual(ui.dump_button.winfo_manager(), "pack")
                self.assertFalse(ui.change_button.winfo_manager())
                with (
                    patch("guardian_tales.launcher.ui.filedialog.askdirectory", return_value=temp),
                    patch(
                        "guardian_tales.launcher.ui.filedialog.askopenfilenames",
                        return_value=("base.apk", "split.apk"),
                    ),
                    patch(
                        "guardian_tales.launcher.ui.filedialog.askopenfilename",
                        return_value="content-manifest.json",
                    ),
                    patch.object(ui, "task") as task,
                    patch("guardian_tales.launcher.ui.selected_version", return_value="3.58.0"),
                    patch("guardian_tales.launcher.ui.install_dump") as dump,
                    patch("guardian_tales.launcher.ui.install_content") as pack,
                ):
                    menu = ui.change_button.nametowidget(str(ui.change_button["menu"]))
                    for replace in (False, True):
                        if replace:
                            ui.session.content.mkdir(parents=True)
                            with patch(
                                "guardian_tales.launcher.ui.content_status",
                                return_value="installed",
                            ):
                                ui.render()
                            self.assertEqual(ui.change_button.winfo_manager(), "pack")
                            menu.invoke(0)
                        else:
                            ui.dump_button.invoke()
                        task.call_args.args[1]()
                        dump.assert_called_with(
                            temp,
                            ("base.apk", "split.apk"),
                            ui.session.content,
                            progress=ui.report_progress,
                            replace=replace,
                            expected_kr=False,
                        )
                    menu.invoke(1)
                    task.call_args.args[1]()
                    pack.assert_called_once_with(
                        "content-manifest.json",
                        ui.session.content,
                        progress=ui.report_progress,
                        replace=True,
                        expected_kr=False,
                    )
            finally:
                for event in root.tk.splitlist(root.tk.call("after", "info")):
                    root.after_cancel(event)
                root.destroy()

    def test_setup_switches_to_play_only_after_files_and_account_are_ready(self):
        import tkinter as tk

        from guardian_tales.launcher.ui import Launcher

        with tempfile.TemporaryDirectory() as temp, patch.object(Launcher, "detect"):
            root = tk.Tk()
            root.withdraw()
            try:
                ui = Launcher(root, Path(temp))
                root.update()
                self.assertEqual(ui.tabs.select(), str(ui.setup_page))
                self.assertEqual(ui.navigation.get(), str(ui.setup_page))
                self.assertFalse(ui.export_button.winfo_manager())
                self.assertEqual(ui.save_button.winfo_manager(), "pack")
                content = ui.session.content
                (content / "reference").mkdir(parents=True)
                for name in (
                    "manifest.json",
                    "reference/static_data_get.bin",
                ):
                    (content / name).touch()
                (content / "content-manifest.json").write_text(
                    json.dumps({"client": {"version": "3.57.0", "version_code": 431}})
                )
                (content / "import-report.json").write_text(
                    json.dumps({"result": "PASS", "content_id": "test"})
                )
                ui.render()
                self.assertEqual(ui.tabs.select(), str(ui.setup_page))
                self.assertTrue(ui.start_button.instate(["disabled"]))

                ui.feedback = ui.files_status
                ui.show_progress("Verifying resources", 8200, 15941)
                self.assertIn("8,200 / 15,941", ui.files_status.label["text"])
                self.assertEqual(int(ui.files_status.bar["value"]), 8200)
                ui.show_progress("Checking account integrity", 0, 0)
                self.assertFalse(ui.files_status.winfo_manager())
                self.assertEqual(ui.account_status.winfo_manager(), "pack")
                ui.account_status.clear()

                ui.session.state.mkdir()
                (ui.session.state / "server.sqlite3").touch()
                ui.render()
                self.assertEqual(ui.tabs.select(), str(ui.play_page))
                root.update()
                self.assertEqual(ui.navigation.get(), str(ui.play_page))
                self.assertFalse(ui.start_button.instate(["disabled"]))
                self.assertEqual(ui.export_button.winfo_manager(), "pack")
                self.assertFalse(ui.export_button.instate(["disabled"]))
                ui.tabs.select(ui.setup_page)
                ui.render()
                self.assertEqual(ui.tabs.select(), str(ui.setup_page))
                self.assertEqual(ui.verify_button.winfo_manager(), "pack")
                self.assertEqual(ui.change_button.winfo_manager(), "pack")
                self.assertFalse(ui.change_button.instate(["disabled"]))
                self.assertFalse(ui.drive_button.winfo_manager())

                ui.busy = True
                ui.render()
                self.assertTrue(ui.change_button.instate(["disabled"]))
                ui.busy = False
                ui.tabs.select(ui.play_page)
                ui.session.workers = {"game": Mock()}
                ui.session.panel_port = 17658
                ui.render()
                self.assertFalse(ui.start_button.winfo_manager())
                self.assertEqual(ui.open_button.winfo_manager(), "pack")
                self.assertTrue(ui.selector.instate(["disabled"]))
                self.assertFalse(ui.stop_button.instate(["disabled"]))
                self.assertTrue(ui.export_button.instate(["disabled"]))
                self.assertTrue(ui.change_button.instate(["disabled"]))
            finally:
                for event in root.tk.splitlist(root.tk.call("after", "info")):
                    root.after_cancel(event)
                root.destroy()

    def test_remembered_instance_name_and_offline_status_follow_the_selection(self):
        import tkinter as tk

        from guardian_tales.launcher.ui import Launcher

        with tempfile.TemporaryDirectory() as temp:
            profile = Path(temp)
            settings = profile / "launcher.json"
            settings.write_text(json.dumps({"target": "MuMu 2 · GT-CLEAN"}))
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            rows = [(2, "GT-CLEAN", False), (3, "GT-CLEAN", True)]
            with (
                patch("guardian_tales.launcher.ui.instances", return_value=rows),
                patch("threading.Thread.start", lambda thread: thread.run()),
            ):
                ui = Launcher(root, profile)
                ui.poll()
            self.assertEqual(ui.selector["text"], "GT-CLEAN")
            self.assertIn("Instance 2", ui.platform["text"])
            self.assertIn("Offline", ui.platform["text"])
            ui.target_menu.invoke(2)
            self.assertEqual(ui.selection(), (3, "GT-CLEAN"))
            self.assertNotIn("Offline", ui.platform["text"])
            self.assertEqual(json.loads(settings.read_text())["target"], "MuMu 3 · GT-CLEAN")
            ui.target_menu.invoke(0)
            self.assertIsNone(ui.selection())
            self.assertEqual(ui.selector["text"], "Server only")
            for event in root.tk.splitlist(root.tk.call("after", "info")):
                root.after_cancel(event)


class LauncherProfileTests(unittest.TestCase):
    def test_corrupt_settings_are_backed_up_before_reset_on_both_platforms(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("launcher.json", "preview-settings.json"):
            for raw in (b'{"target":', b"null", b"\xff", b"[]"):
                path = home / name
                path.write_bytes(raw)
                backups = []
                _, _, settings = profiles.load_profile(
                    home, "Global", Session, name, backups=backups
                )
                self.assertEqual(settings, {})
                self.assertEqual(json.loads(path.read_text()), {})
                self.assertEqual(backups[0].read_bytes(), raw)
                profiles.load_profile(home, "Global", Session, name, backups=backups)
                self.assertEqual(len(backups), 1)
            self.assertEqual(len(list(home.glob(name + ".*.bak"))), 4)

    def test_failed_settings_recovery_can_retry_without_losing_either_save(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        saves = []
        for label in ("Global", "KR"):
            path = profiles.profile_path(home, "Global", label) / "local/state/server.sqlite3"
            path.parent.mkdir(parents=True)
            path.write_bytes(label.encode())
            saves.append(path)
        for name in ("launcher.json", "preview-settings.json"):
            path = home / name
            raw = b'{"confirmed":'
            path.write_bytes(raw)
            with (
                patch.object(Path, "replace", side_effect=PermissionError),
                self.assertRaises(PermissionError),
            ):
                profiles.load_profile(home, "Global", Session, name)
            self.assertEqual(path.read_bytes(), raw)
            _, _, settings = profiles.load_profile(home, "Global", Session, name)
            self.assertEqual(settings, {})
            self.assertEqual([p.read_bytes() for p in home.glob(name + ".*.bak")], [raw, raw])
            self.assertEqual([p.read_bytes() for p in saves], [b"Global", b"KR"])

    def test_invalid_target_keeps_valid_preferences_but_requires_confirmation(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / "launcher.json"
        path.write_text(
            json.dumps(
                {
                    "target": [],
                    "confirmed": [1, "GT"],
                    "confirmed_kr": [2, "KR"],
                    "cli": "bad\x00path",
                    "serial": "valid",
                }
            )
        )
        _, _, settings = profiles.load_profile(home, "Global", Session, path.name)
        self.assertEqual(settings, {"serial": "valid"})

    def test_recover_region_from_installed_files_without_moving_either_save(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        marker = home / "launcher-region.json"
        content = home / "local/client-data"
        content.mkdir(parents=True)
        (content / "content-manifest.json").write_text('{"client":{"version":"3.59.0"}}')
        for root in (home, home / "regions/Global"):
            state = root / "local/state"
            state.mkdir(parents=True)
            (state / "server.sqlite3").write_text(root.name)
        marker.write_bytes(b'{"active":')
        backups = []
        self.assertEqual(profiles.initial_regions(home, marker, backups=backups), ("KR", "KR"))
        self.assertEqual(backups[0].read_bytes(), b'{"active":')
        self.assertEqual(json.loads(marker.read_text()), {"base": "KR", "active": "KR"})
        for root in (home, home / "regions/Global"):
            self.assertEqual((root / "local/state/server.sqlite3").read_text(), root.name)

    def test_never_guess_region_of_an_unidentified_save_with_broken_marker(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        marker = home / "launcher-region.json"
        marker.write_bytes(b"{")
        state = home / "local/state"
        state.mkdir(parents=True)
        (state / "server.sqlite3").touch()
        with self.assertRaisesRegex(ValueError, "Cannot identify"):
            profiles.initial_regions(home, marker)
        self.assertEqual(marker.read_bytes(), b"{")

    def test_region_marker_takes_precedence_and_rejects_unknown_labels(self):
        from guardian_tales.launcher import profiles

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        marker = home / "launcher-region.json"
        profiles.write_settings(marker, {"base": "KR", "active": "Global"})
        self.assertEqual(profiles.initial_regions(home, marker), ("KR", "Global"))
        for base, active in (("KR", "unknown"), ("unknown", "Global")):
            profiles.write_settings(marker, {"base": base, "active": active})
            with self.assertRaisesRegex(ValueError, "Invalid launcher region"):
                profiles.initial_regions(home, marker)

    def test_drive_discovery_skips_large_content_and_existing_player_data(self):
        from guardian_tales.launcher.setup import discover_drive_files

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        manifest = folder / "content-manifest.json"
        save = folder / "a/b/c/d/guardian-tales-save-import-1.ZIP"
        save.parent.mkdir(parents=True)
        manifest.touch()
        save.touch()
        for name in ("AssetBundles", "resources", "reference", "Player data", "a/b/c/d/e"):
            excluded = folder / name
            excluded.mkdir()
            (excluded / manifest.name).touch()
            (excluded / save.name).touch()
        self.assertEqual(discover_drive_files(folder), ([manifest], [save]))


class MuMuDiscoveryTests(unittest.TestCase):
    def test_find_cli_across_installations_and_saved_paths(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.dict(sessions.os.environ, {"ProgramFiles": temp}),
        ):
            vendor = Path(temp) / "Netease"
            legacy = vendor / "MuMuPlayerGlobal-12.0/nx_main/mumu-cli.exe"
            current = vendor / "MuMuPlayer/nx_main/mumu-cli.exe"
            custom = Path(temp) / "custom/mumu-cli.exe"
            self.assertFalse(sessions.find_mumu_cli().is_file())
            current.parent.mkdir(parents=True)
            current.touch()
            self.assertEqual(sessions.find_mumu_cli(), current)
            self.assertEqual(sessions.find_mumu_cli(str(custom)), current)
            legacy.parent.mkdir(parents=True)
            legacy.touch()
            self.assertEqual(sessions.find_mumu_cli(), legacy)
            self.assertEqual(sessions.find_mumu_cli(str(current)), current)
            custom.parent.mkdir()
            custom.touch()
            self.assertEqual(sessions.find_mumu_cli(str(custom)), custom)


class LauncherUpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "Application").mkdir()
        (self.root / updates.STAMP).write_text("0")
        self.data = self.root / "Player data"
        self.data.mkdir()
        for name in ("server.sqlite3", "resource", "launcher.json"):
            (self.data / name).write_bytes(name.encode())

    def package(self, build, extra=None, *, version=None):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr(updates.STAMP, str(build))
            if version:
                archive.writestr(updates.VERSION_STAMP, version)
            archive.writestr("Launcher.exe", "test executable")
            if extra:
                archive.writestr(extra, "unexpected")
        blob = content.getvalue()
        release = updates.Release(
            build, "https://example.invalid/update", len(blob), hashlib.sha256(blob).hexdigest()
        )
        return blob, release

    def install(self, source, release, content, *, runtime_error=None):
        with (
            patch.object(updates, "urlopen", return_value=io.BytesIO(content)),
            patch.object(updates, "check_runtime", side_effect=runtime_error),
        ):
            updates.install(source, release, lambda _: None)

    def test_update_tls_adds_packaged_roots_to_the_default_context(self):
        context = ssl.create_default_context()
        with (
            patch.object(updates.ssl, "create_default_context", return_value=context),
            patch.object(updates, "certifi", Mock(where=Mock(return_value="roots.pem"))),
            patch.object(context, "load_verify_locations") as load,
        ):
            self.assertIs(updates.update_tls_context(), context)
        load.assert_called_once_with(cafile="roots.pem")
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_release_lookup_and_download_use_the_update_context(self):
        blob, release = self.package(2)
        with (
            patch.object(updates, "update_tls_context") as tls,
            patch.object(
                updates, "urlopen", side_effect=[io.BytesIO(b"[]"), io.BytesIO(blob)]
            ) as get,
        ):
            self.assertIsNone(updates.latest_release())
            updates.download(release, self.root / "update.zip", lambda _: None)
        self.assertEqual(
            [call.kwargs["context"] for call in get.call_args_list], [tls.return_value] * 2
        )

    def test_windows_updates_preserve_both_regions_and_active_selection(self):
        self.check_region_updates("Global", "KR")

    def test_windows_updates_preserve_a_korean_base_profile(self):
        self.check_region_updates("KR", "Global")

    def check_region_updates(self, base, active):
        from guardian_tales.content.versions import client_identity, installed_version
        from guardian_tales.launcher import profiles

        versions = {"Global": "3.58.0", "KR": "3.59.0"}
        for label, version in versions.items():
            profile = self.data if label == base else self.data / "regions" / label
            session = Session(profile)
            session.state.mkdir(parents=True)
            with closing(sqlite3.connect(session.state / "server.sqlite3")) as db, db:
                db.execute("CREATE TABLE progress (region TEXT)")
                db.execute("INSERT INTO progress VALUES (?)", (label,))
            session.content.mkdir()
            (session.content / "content-manifest.json").write_text(
                json.dumps({"client": client_identity(version)})
            )
            profiles.write_settings(profile / "launcher.json", {"target": label})

        marker = self.data / "launcher-region.json"
        self.assertEqual(profiles.initial_regions(self.data, marker), (base, base))
        profiles.write_settings(marker, {"base": base, "active": active})
        before = {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        # Model the published Windows 1.4.3 stamps and a synthetic sequence
        # of successors. Exercise both slots, including a failed runtime check.
        package = self.root
        (package / updates.STAMP).write_text("29")
        (package / updates.VERSION_STAMP).write_text("1.4.3")
        self.assertEqual(updates.installed_details(package), ("1.4.3", 29))
        for number, slot in enumerate(("A", "B", "A"), start=30):
            version = f"1.4.{number - 26}"
            blob, release = self.package(number, version=version)
            self.assertTrue(updates.is_newer(package, release))
            if number == 31:
                with self.assertRaises(OSError):
                    self.install(package, release, blob, runtime_error=OSError("cannot start"))
                self.assertEqual((self.root / updates.STORE / "current").read_text(), "A")
                for path, data in before.items():
                    self.assertEqual(path.read_bytes(), data, path)
            self.install(package, release, blob)
            package = self.root / updates.STORE / slot
            self.assertEqual(updates.installed_details(package), (version, number))
            self.assertFalse(updates.is_newer(package, release))
            home = updates.installation_root(package) / "Player data"
            self.assertEqual(home, self.data)
            self.assertEqual(profiles.initial_regions(home, marker), (base, active))
            for path, data in before.items():
                self.assertEqual(path.read_bytes(), data, path)
            for label, version in versions.items():
                folder = profiles.profile_path(home, base, label)
                session, _, settings = profiles.load_profile(
                    folder, label, Session, "launcher.json"
                )
                self.assertEqual(settings["target"], label)
                self.assertEqual(installed_version(session.content), version)
                with closing(sqlite3.connect(session.state / "server.sqlite3")) as db:
                    self.assertEqual(
                        db.execute("SELECT region FROM progress").fetchall(), [(label,)]
                    )

    def test_rotation_keeps_profile_and_original_while_updating_three_times(self):
        store = self.root / updates.STORE
        package = self.root
        for number, slot in enumerate(("A", "B", "A"), start=1):
            blob, release = self.package(number)
            self.install(package.parent / ".." / package.parent.name / package.name, release, blob)
            package = store / slot
            self.assertEqual((store / "current").read_text(), slot)
            self.assertEqual(updates.installation_root(package), self.root)
            self.assertEqual(updates.installed_build(package), number)
        self.assertEqual(updates.installed_build(self.root), 0)
        self.assertEqual(updates.installed_build(store / "B"), 2)
        for path in self.data.iterdir():
            self.assertEqual(path.read_bytes(), path.name.encode())
        with self.assertRaisesRegex(ValueError, "already installed"):
            self.install(package, release, blob)

    def test_failed_or_interrupted_update_keeps_previous_selection_and_can_retry(self):
        blob, release = self.package(1)
        self.install(self.root, release, blob)
        store = self.root / updates.STORE
        blob, release = self.package(2)
        for content in (blob[:-1], bytes(len(blob)), blob + b"extra"):
            with self.assertRaises(ValueError):
                self.install(store / "A", release, content)
        with self.assertRaises(OSError):
            self.install(store / "A", release, blob, runtime_error=OSError("cannot start"))
        with patch.object(updates.os, "replace", side_effect=PermissionError("busy")):
            with self.assertRaises(PermissionError):
                self.install(store / "A", release, blob)
        self.assertEqual((store / "current").read_text(), "A")
        self.install(store / "A", release, blob)
        self.assertEqual((store / "current").read_text(), "B")

    def test_build_10_upgrades_to_public_version_1_0(self):
        (self.root / updates.STAMP).write_text("10")
        self.assertEqual(updates.installed_label(self.root), "Build 10")
        blob, release = self.package(11, version="1.0")
        self.install(self.root, release, blob)
        package = self.root / updates.STORE / "A"
        self.assertEqual(updates.installed_build(package), 11)
        self.assertEqual(updates.installed_label(package), "Version 1.0")
        for path in self.data.iterdir():
            self.assertEqual(path.read_bytes(), path.name.encode())

    def test_unexpected_package_paths_and_version_are_rejected(self):
        for path in (
            "Player data/server.sqlite3",
            "Application/../../lost",
            "Application/f:ile",
            r"Application/..\outside",
        ):
            blob, release = self.package(1, path)
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Unexpected path"):
                self.install(self.root, release, blob)
        blob, release = self.package(1)
        wrong = updates.Release(2, release.url, release.size, release.sha256)
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.install(self.root, wrong, blob)
        self.assertFalse((self.root / updates.STORE / "current").exists())

    def test_release_notes_skip_installation_text_and_support_manual_releases(self):
        for body in (
            None,
            "",
            "## Installation\nDownload the ZIP",
            "Windows x64 launcher and local backend from main (abc).",
            "Apple Silicon launcher and local backend from main (abc).",
        ):
            self.assertEqual(updates.release_notes(body), "")
        self.assertEqual(
            updates.release_notes("New gear!\n* More choices"), "New gear!\n• More choices"
        )

    def test_only_the_newest_published_windows_package_is_offered(self):
        def metadata(build, repository="some-owner/some-renamed-project"):
            tag = f"launcher-win-{build}"
            base = f"https://github.com/{repository}/releases"
            asset = dict(
                state="uploaded",
                size=64,
                name=updates.ASSET,
                digest="sha256:" + "1" * 64,
                browser_download_url=f"{base}/download/{tag}/{updates.ASSET}",
            )
            return dict(tag_name=tag, html_url=f"{base}/tag/{tag}", draft=False, assets=[asset])

        older, newer, draft = metadata(9), metadata(10), metadata(11)
        newer["body"] = (
            "## What's new\r\n\r\n- New heroes\r\n- New maps\r\n\r\n## Installation\r\nDownload"
        )
        draft["draft"] = True
        with patch.object(
            updates,
            "urlopen",
            side_effect=[
                io.BytesIO(
                    json.dumps([older, draft] + [dict(tag_name="other", draft=False)] * 98).encode()
                ),
                io.BytesIO(json.dumps([newer]).encode()),
            ],
        ) as get:
            release = updates.latest_release()
            self.assertEqual(release.build, 10)
            self.assertEqual(release.notes, "• New heroes\n• New maps")
        endpoint = "https://api.github.com/repositories/1460339275/releases"
        self.assertEqual(
            [call.args[0].full_url for call in get.call_args_list],
            [f"{endpoint}?per_page=100&page={page}" for page in (1, 2)],
        )
        misplaced = metadata(10, "another-owner/another-repo")
        misplaced["html_url"] = newer["html_url"]
        with patch.object(
            updates, "urlopen", return_value=io.BytesIO(json.dumps([misplaced]).encode())
        ):
            with self.assertRaisesRegex(ValueError, "no verified Windows package"):
                updates.latest_release()
        newer["assets"][0]["digest"] = None
        with patch.object(
            updates, "urlopen", return_value=io.BytesIO(json.dumps([newer, older]).encode())
        ):
            with self.assertRaisesRegex(ValueError, "no verified Windows package"):
                updates.latest_release()
        with patch.object(updates, "urlopen", return_value=io.BytesIO(b"[]")):
            self.assertIsNone(updates.latest_release())
        stable, preview = metadata(11), metadata(12)
        stable["name"] = "Windows launcher 1.0"
        preview["prerelease"] = True
        with patch.object(
            updates, "urlopen", return_value=io.BytesIO(json.dumps([preview, stable]).encode())
        ):
            release = updates.latest_release()
        self.assertEqual(release.build, 11)
        self.assertEqual(release.label, "Version 1.0")


class LauncherImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.destination = self.root / "profile/state"
        self.path = self.root / "backup.zip"
        database = self.root / "server.sqlite3"
        db = sqlite3.connect(database)
        try:
            db.execute("CREATE TABLE imported_account (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO imported_account VALUES (1)")
            db.commit()
        finally:
            db.close()
        self.data = database.read_bytes()

    def archive(self, checksum):
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("server.sqlite3", self.data)
            archive.writestr("server.sqlite3.sha256", checksum + "  server.sqlite3\n")

    def test_import_only_once(self):
        self.archive(hashlib.sha256(self.data).hexdigest())
        import_account(self.path, self.destination)
        self.assertEqual(self.data, (self.destination / "server.sqlite3").read_bytes())
        with self.assertRaisesRegex(ValueError, "already has"):
            import_account(self.path, self.destination)

    def test_empty_directory_is_reusable_only_after_successful_validation(self):
        self.destination.mkdir(parents=True)
        self.assertTrue(can_import_account(self.destination))
        self.archive("0" * 64)
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            import_account(self.path, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])
        self.archive(hashlib.sha256(self.data).hexdigest())
        import_account(self.path, self.destination)
        self.assertEqual((self.destination / "server.sqlite3").read_bytes(), self.data)
        self.assertFalse(can_import_account(self.destination))

    def test_failed_publication_restores_empty_folder_for_another_attempt(self):
        self.destination.mkdir(parents=True)
        self.archive(hashlib.sha256(self.data).hexdigest())
        with (
            patch.object(Path, "rename", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            import_account(self.path, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [])
        self.assertTrue(import_account(self.path, self.destination))

    def test_existing_hidden_files_or_concurrent_write_are_preserved(self):
        self.destination.mkdir(parents=True)
        export_account(self.root, self.path, region="KR")
        lock = self.destination / ".state.lock"

        def confirm(region, version):
            lock.write_bytes(b"busy")
            return True

        with self.assertRaisesRegex(ValueError, "now in use"):
            import_account(self.path, self.destination, confirm=confirm)
        self.assertFalse(can_import_account(self.destination))
        with self.assertRaisesRegex(ValueError, "already has"):
            import_account(self.path, self.destination)
        self.assertEqual(list(self.destination.iterdir()), [lock])
        self.assertEqual(lock.read_bytes(), b"busy")

    def test_legacy_invalid_or_oversized_labels_are_ignored(self):
        for i, raw in enumerate(
            (None, b"[", b"[]", b'{"region":"Unknown"}', b'{"region":"KR"}' + b" " * 4096)
        ):
            with self.subTest(i=i):
                self.archive(hashlib.sha256(self.data).hexdigest())
                if raw:
                    with zipfile.ZipFile(self.path, "a") as source:
                        source.writestr("save-info.json", raw)
                confirm = Mock(return_value=False)
                dest = self.root / f"state-{i}"
                import_account(self.path, dest, confirm=confirm)
                confirm.assert_not_called()
                self.assertEqual((dest / "server.sqlite3").read_bytes(), self.data)

    def test_only_safe_version_text_is_passed_to_confirmation_after_integrity_checks(self):
        confirm = Mock(return_value=False)
        for checksum in ("0" * 64, hashlib.sha256(self.data).hexdigest()):
            self.archive(checksum)
            with zipfile.ZipFile(self.path, "a") as source:
                source.writestr("save-info.json", b'{"region":"KR","version":"PRIVATE"}')
            if checksum == "0" * 64:
                with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                    import_account(self.path, self.destination, confirm=confirm)
                confirm.assert_not_called()
            else:
                self.assertFalse(import_account(self.path, self.destination, confirm=confirm))
                confirm.assert_called_once_with("KR", None)
            self.assertFalse(self.destination.exists())

    def test_bad_zip_and_invalid_database_leave_no_save(self):
        self.path.write_bytes(b"not a zip")
        with self.assertRaisesRegex(ValueError, "damaged or incomplete"):
            import_account(self.path, self.destination)
        self.data = b"not a database"
        self.archive(hashlib.sha256(self.data).hexdigest())
        with self.assertRaisesRegex(ValueError, "Cannot verify"):
            import_account(self.path, self.destination)
        self.assertFalse(self.destination.exists())

    def test_retry_after_bad_hash(self):
        self.archive("0" * 64)
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            import_account(self.path, self.destination)
        self.assertFalse(self.destination.exists())
        self.archive(hashlib.sha256(self.data).hexdigest())
        import_account(self.path, self.destination)

    def test_diagnostics_only_remember_accepted_imports_for_this_profile(self):
        from guardian_tales.launcher.diagnostic_files import import_label

        export_account(self.root, self.path, region="KR", version="3.59.0")
        self.assertFalse(import_account(self.path, self.destination, confirm=lambda *_: False))
        self.assertEqual(import_label(self.destination, "Global", "3.58.0"), "No label available")
        self.assertTrue(import_account(self.path, self.destination, confirm=lambda *_: True))
        self.assertIn(
            "KR 3.59.0 (different region", import_label(self.destination, "Global", "3.58.0")
        )
        self.assertEqual(import_label(self.root, "Global", "3.58.0"), "No label available")
        self.assertEqual([p.name for p in self.destination.iterdir()], ["server.sqlite3"])

    def test_export_labels_the_source_without_affecting_the_destination(self):
        for region, version, code in (
            ("Global", "3.57.0", 431),
            ("Global", "3.58.0", 433),
            ("KR", "3.59.0", 435),
            ("KR", None, None),
        ):
            with self.subTest(region=region, version=version):
                export_account(self.root, self.path, region=region, version=version)
                with zipfile.ZipFile(self.path) as archive:
                    self.assertCountEqual(
                        archive.namelist(),
                        ["server.sqlite3", "server.sqlite3.sha256", "save-info.json"],
                    )
                    self.assertEqual(
                        json.loads(archive.read("save-info.json")),
                        {"region": region, "version": version, "version_code": code},
                    )
                destination = (
                    self.root / ("Global" if region == "KR" else "KR") / str(version) / "state"
                )
                import_account(self.path, destination)
                self.assertEqual([p.name for p in destination.iterdir()], ["server.sqlite3"])
                with closing(sqlite3.connect(destination / "server.sqlite3")) as db:
                    self.assertEqual(db.execute("SELECT id FROM imported_account").fetchone(), (1,))

    def test_untrusted_zip_metadata_cannot_change_import_or_bypass_checks(self):
        self.archive("0" * 64)
        with zipfile.ZipFile(self.path, "a") as bundle:
            bundle.writestr("save-info.json", b'{"region":"KR","version":"3.59.0"}')
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            import_account(self.path, self.destination)
        self.archive(hashlib.sha256(self.data).hexdigest())
        with zipfile.ZipFile(self.path, "a") as bundle:
            bundle.writestr("save-info.json", b'{"region":"../elsewhere"')
        import_account(self.path, self.destination)
        self.assertEqual((self.destination / "server.sqlite3").read_bytes(), self.data)

    def test_invalid_export_metadata_keeps_the_previous_backup(self):
        self.path.write_bytes(b"previous")
        for region, version in (
            ("KR", "3.58.0"),
            ("Global", "3.59.0"),
            ("Private", None),
            ("KR", "unknown"),
        ):
            with self.assertRaises(ValueError):
                export_account(self.root, self.path, region=region, version=version)
            self.assertEqual(self.path.read_bytes(), b"previous")

    def test_restore_committed_wal_from_current_and_legacy_exports(self):
        state = self.root / "current"
        state.mkdir()
        (state / "server.sqlite3").write_bytes(self.data)
        (state / "private.txt").touch()
        trial = "andras-myth-trial.sqlite3"
        with closing(sqlite3.connect(state / "server.sqlite3")) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE progress (floor INTEGER)")
            db.execute("INSERT INTO progress VALUES (1415)")
            db.commit()
            (state / trial).write_bytes(b"retired data")
            export_account(state, self.path)
            with zipfile.ZipFile(self.path) as archive:
                self.assertCountEqual(
                    archive.namelist(), ["server.sqlite3", "server.sqlite3.sha256"]
                )
            for legacy in (False, True):
                with self.subTest(legacy=legacy):
                    if legacy:
                        with zipfile.ZipFile(self.path, "a") as archive:
                            archive.writestr(trial, self.data)
                            archive.writestr(
                                trial + ".sha256", hashlib.sha256(self.data).hexdigest()
                            )
                    restored = self.root / f"restored-{legacy}"
                    import_account(self.path, restored)
                    self.assertFalse((restored / trial).exists())
                    with closing(sqlite3.connect(restored / "server.sqlite3")) as copy:
                        self.assertEqual(
                            copy.execute("SELECT floor FROM progress").fetchone(), (1415,)
                        )

    def test_failed_export_preserves_the_existing_backup_and_local_account(self):
        state = self.root
        self.path.write_bytes(b"previous backup")
        with StateLock(state), self.assertRaisesRegex(RuntimeError, "in use"):
            export_account(state, self.path)
        with self.assertRaisesRegex(ValueError, "zip file"):
            export_account(state, self.root / "server.sqlite3")
        with self.assertRaisesRegex(ValueError, "no local account"):
            export_account(state / "absent", self.path)
        self.assertEqual((state / "server.sqlite3").read_bytes(), self.data)
        with closing(sqlite3.connect(state / "server.sqlite3")) as db:
            db.execute("DELETE FROM imported_account")
            db.commit()
        with self.assertRaisesRegex(ValueError, "No imported account"):
            export_account(state, self.path)
        self.assertEqual(self.path.read_bytes(), b"previous backup")
        self.assertFalse(list(self.root.glob(".gt-save-*")))

    def test_bad_content_preserves_profile(self):
        manifest = self.root / "content-manifest.json"
        manifest.write_text("{}")
        with self.assertRaises(ValueError):
            install_content(manifest, self.destination)
        self.assertFalse(self.destination.exists())


class LauncherPlayTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.session = Session(root)
        self.session.state.mkdir(parents=True)
        (self.session.state / "server.sqlite3").touch()
        self.cli = root / "mumu-cli.exe"
        self.cli.touch()
        self.target = (2, "Test")
        self.status = Mock()
        self.connect = stack.enter_context(patch.object(sessions, "connect_device"))
        self.device = self.connect.return_value
        self.device.name = "Test"
        self.component = PACKAGE + "/com.unity3d.player.UnityPlayerActivity"
        stack.enter_context(patch.object(sessions, "content_status", return_value="test"))
        stack.enter_context(patch.object(sessions, "require_free_ports"))
        stack.enter_context(patch.object(sessions, "preflight"))
        stack.enter_context(patch.object(sessions.socket, "create_connection"))
        stack.enter_context(patch.object(self.session, "prepare_cert"))
        stack.enter_context(patch.object(self.session, "spawn", side_effect=self.spawn))
        stack.enter_context(
            patch.object(
                sessions, "active_services", return_value=[(10100,), (18081,), (19100,), (19881,)]
            )
        )
        self.session.logs.mkdir()

    def spawn(self, name, args):
        process = Mock()
        process.poll.return_value = None
        self.session.workers[name] = process
        (self.session.logs / (name + ".log")).write_text(
            "BRIDGE READY:" if name == "bridge" else ""
        )

    def play(self):
        self.session.start(self.cli, self.target, self.status, launch_game=True)

    def test_missing_game_installs_the_imported_apk_set_before_starting(self):
        (self.session.content / "installers").mkdir(parents=True)
        packages = ["copied-base.apk", "copied-split.apk"]
        with (
            patch.object(
                sessions,
                "check_build",
                side_effect=[SessionIssue("Missing", "Install APK files"), None],
            ),
            patch.object(sessions, "imported_apks", return_value=packages),
            patch.object(sessions, "install_apks") as install,
        ):
            self.session.start(self.cli, self.target, self.status)
        install.assert_called_once_with(self.cli, self.target, packages, version="3.57.0")
        self.assertIn("game", self.session.workers)

    def test_play_opens_only_the_selected_package_after_readiness(self):
        def adb(*args):
            if "dumpsys" in args:
                return b"versionName=3.57.0\nversionCode=431"
            self.assertEqual(self.session.panel_port, 17658)
            self.assertIn("bridge", self.session.workers)
            if "resolve-activity" in args:
                self.assertEqual(args[-2:], ("-p", PACKAGE))
                return ("priority=0\r\n" + self.component + "\r\n").encode()
            self.assertIn("start", args)
            self.assertEqual(args[-2:], ("-n", self.component))
            return b"Starting: Intent\r\nStatus: ok\r\nComplete"

        self.device.adb.side_effect = adb
        self.play()
        self.connect.assert_called_once_with(self.cli, self.target)
        self.assertEqual(self.device.adb.call_count, 3)
        self.session.stop()
        with self.assertRaisesRegex(RuntimeError, "Start a local MuMu session"):
            self.session.open_game()

    def test_server_only_starts_without_contacting_android(self):
        self.session.start(self.cli, None, self.status, launch_game=True)
        self.assertEqual(set(self.session.workers), {"game", "cdn"})
        self.assertEqual(self.session.panel_port, 19658)
        self.connect.assert_not_called()
        self.session.stop()

    def test_server_only_uses_isolated_ports_and_regional_certificates_for_each_build(self):
        from guardian_tales.content.versions import CLIENTS, client_identity

        self.session.content.mkdir()
        manifest = self.session.content / "content-manifest.json"
        for version, client in CLIENTS.items():
            with self.subTest(version=version):
                manifest.write_text(json.dumps({"client": client_identity(version)}))
                self.session.spawn.reset_mock()
                self.session.start(self.cli, None, self.status, launch_game=True)
                commands = dict(c.args for c in self.session.spawn.call_args_list)
                self.assertEqual(list(commands), ["game", "cdn"])
                game, cdn = commands["game"], commands["cdn"]
                cert = "client-tls-kr" if client.distribution.region == "kr" else "client-tls"
                self.assertEqual(self.session.client_version, version)
                self.assertEqual(game[game.index("--cert-dir") + 1], self.session.local / cert)
                for flag, port in (
                    ("--api-port", 19100),
                    ("--auth-port", 19500),
                    ("--status-port", 19657),
                    ("--raid-panel-port", 19658),
                ):
                    self.assertEqual(game[game.index(flag) + 1], port, flag)
                self.assertEqual(cdn[cdn.index("--port") + 1], 19881)
                self.assertEqual(self.session.panel_port, 19658)
                self.connect.assert_not_called()
                self.session.stop()

    def test_device_build_must_match_the_selected_game_files(self):
        self.session.content.mkdir()
        (self.session.content / "content-manifest.json").write_text(
            json.dumps({"client": {"version": "3.58.0", "version_code": 433}})
        )
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"
        with self.assertRaises(sessions.GameUpdateRequired) as update:
            self.session.start(self.cli, self.target, self.status)
        self.assertEqual(update.exception.action, "Update game")
        self.assertEqual(update.exception.installed_version, "3.57.0")
        self.assertEqual(update.exception.version, "3.58.0")
        self.assertFalse(self.session.workers)
        self.device.adb.return_value = b"versionName=3.58.0\nversionCode=433"
        self.session.start(self.cli, self.target, self.status)
        bridge = next(c.args[1] for c in self.session.spawn.call_args_list if c.args[0] == "bridge")
        self.assertEqual(bridge[bridge.index("--client-version") + 1], "3.58.0")
        sessions.preflight.assert_called_once_with(self.session.cert, 18081, "3.58.0")
        self.session.stop()

    def test_kr_play_checks_and_opens_only_the_korean_package(self):
        self.session.content.mkdir()
        (self.session.content / "content-manifest.json").write_text(
            json.dumps({"client": {"version": "3.59.0", "version_code": 435, "region": "kr"}})
        )
        package = "com.kakaogames.gdtskr"
        component = package + "/.Main"
        self.device.adb.side_effect = [
            b"versionName=3.59.0\nversionCode=435",
            self.component.encode(),
            component.encode(),
            b"Status: ok",
        ]
        with self.assertRaisesRegex(SessionIssue, "could not find"):
            self.play()
        self.assertEqual(self.session.cert.name, "client-tls-kr")
        self.device.adb.assert_any_call("shell", "dumpsys", "package", package)
        self.assertEqual(self.device.adb.call_args.args[-2:], ("-p", package))
        sessions.preflight.assert_called_once_with(self.session.cert, 18081, "3.59.0")
        self.session.open_game()
        self.assertEqual(self.device.adb.call_args.args[-2:], ("-n", component))
        self.session.stop()

    def test_app_launch_failure_keeps_session_and_retries_only_the_app(self):
        self.device.adb.side_effect = [
            b"versionName=3.57.0\nversionCode=431",
            b"another.package/.Activity",
            self.component.encode(),
            b"Status: timeout",
            self.component.encode(),
            b"Status: ok",
        ]
        with self.assertRaises(SessionIssue) as first:
            self.play()
        self.assertEqual(first.exception.action, "Retry opening game")
        self.assertEqual(self.device.adb.call_count, 2)
        with self.assertRaisesRegex(SessionIssue, "timeout"):
            self.session.open_game()
        self.session.open_game()
        self.assertEqual(self.session.panel_port, 17658)
        self.connect.assert_called_once()
        self.session.stop()

    def test_unavailable_instance_and_game_offer_matching_actions(self):
        self.connect.side_effect = ValueError("Start the selected Android instance first")
        with self.assertRaises(SessionIssue) as offline:
            self.play()
        self.assertEqual(offline.exception.action, "Refresh MuMu")
        self.connect.side_effect = None
        self.device.adb.return_value = b"Unable to find package"
        with self.assertRaises(SessionIssue) as missing:
            self.play()
        self.assertEqual(missing.exception.action, "Install APK files")
        self.assertFalse(self.session.workers)

    def test_bridge_timeout_stops_other_workers_and_only_retries_the_bridge(self):
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"
        self.session.start(self.cli, self.target, self.status)
        workers = self.session.workers.copy()
        for worker in workers.values():
            worker.stdin = io.BytesIO()
        bridge = workers["bridge"]
        bridge.wait.side_effect = [subprocess.TimeoutExpired("PRIVATE", 180), 0]
        with self.assertRaises(SessionIssue) as pending:
            self.session.stop()
        self.assertEqual(pending.exception.action, "Retry stop")
        self.assertIn("MuMu bridge", str(pending.exception))
        self.assertNotIn("PRIVATE", str(pending.exception))
        self.assertEqual(self.session.workers, {"bridge": bridge})
        self.assertIsNone(self.session.panel_port)
        self.assertIsNone(self.session.game_device)
        with self.assertRaisesRegex(ValueError, "Stop this session"):
            self.play()
        self.session.stop()
        self.session.stop()
        self.assertFalse(self.session.workers)
        for name, worker in workers.items():
            self.assertTrue(worker.stdin.closed)
            worker.terminate.assert_not_called()
            worker.kill.assert_not_called()
            if name != "bridge":
                worker.wait.assert_called_once_with(timeout=30)
        self.assertEqual(bridge.wait.call_count, 2)

    def test_failed_pipe_and_cdn_wait_do_not_skip_game_or_forget_restoration(self):
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"
        self.session.start(self.cli, self.target, self.status)
        self.session.bridge.mkdir()
        (self.session.bridge / "session.json").write_text('{"active":true}')
        bridge, cdn, game = (self.session.workers[name] for name in ("bridge", "cdn", "game"))
        bridge.stdin.closed = False
        bridge.stdin.close.side_effect = [OSError("pipe failed"), None]
        cdn.wait.side_effect = [subprocess.TimeoutExpired("cdn", 30)] * 2 + [0]
        with self.assertRaises(SessionIssue) as first:
            self.session.stop()
        self.assertIn("MuMu bridge", str(first.exception))
        self.assertIn("content server", str(first.exception))
        self.assertEqual(set(self.session.workers), {"bridge", "cdn"})
        game.wait.assert_called_once_with(timeout=30)
        with self.assertRaises(SessionIssue) as second:
            self.session.stop()
        self.assertEqual(second.exception.action, "Retry stop")
        self.assertEqual(set(self.session.workers), {"cdn"})
        with self.assertRaises(SessionIssue) as restored:
            self.session.stop()
        self.assertEqual(restored.exception.action, "Restore MuMu")
        self.assertFalse(self.session.workers)

    def test_server_only_stop_handles_late_exit_and_a_failed_status_check(self):
        self.session.start(self.cli, None, self.status)
        cdn, game = self.session.workers["cdn"], self.session.workers["game"]
        cdn.stdin.closed = False
        cdn.stdin.close.side_effect = BrokenPipeError()
        cdn.poll.return_value = 0
        game.wait.side_effect = [OSError("wait failed"), 0]
        game.poll.side_effect = OSError("poll failed")
        with self.assertRaises(SessionIssue) as failure:
            self.session.stop()
        self.assertIn("game backend", str(failure.exception))
        self.assertEqual(self.session.workers, {"game": game})
        self.session.stop()
        self.assertFalse(self.session.workers)
        cdn.stdin.close.assert_called_once()

    def test_startup_rollback_keeps_only_unconfirmed_workers(self):
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"

        def fail_start(*_):
            self.session.workers["cdn"].wait.side_effect = [OSError("wait failed"), 0]
            raise TimeoutError("not ready")

        with patch.object(self.session, "wait_for", side_effect=fail_start):
            with self.assertRaises(SessionIssue) as failure:
                self.play()
        self.assertEqual(failure.exception.action, "Retry stop")
        self.assertEqual(set(self.session.workers), {"cdn"})
        self.session.stop()
        self.assertFalse(self.session.workers)

    def test_manual_restore_needs_a_clean_exit_and_a_cleared_record(self):
        self.session.bridge.mkdir()
        record = self.session.bridge / "session.json"
        record.write_text('{"active":true}')

        def spawn(name, args, result, *, clear=False):
            self.spawn(name, args)
            worker = self.session.workers[name]
            worker.stdin = io.BytesIO()
            worker.wait.return_value = result
            if clear:
                record.write_text('{"active":false}')

        for exit_code in (1, 0):
            self.session.spawn.side_effect = partial(spawn, result=exit_code)
            with self.subTest(exit_code=exit_code), self.assertRaises(SessionIssue) as failed:
                self.session.restore(self.cli, self.target)
            self.assertEqual(failed.exception.log, self.session.logs / "restore.log")
            self.assertFalse(self.session.workers)
            self.assertTrue(self.session.needs_recovery())

        self.session.spawn.side_effect = partial(spawn, result=0, clear=True)
        self.session.restore(self.cli, self.target)
        self.assertFalse(self.session.workers)
        self.assertFalse(self.session.needs_recovery())

    def test_restore_timeout_can_be_retried_without_starting_another_restore(self):
        self.session.bridge.mkdir()
        record = self.session.bridge / "session.json"
        record.write_text('{"active":true}')

        def stalled(name, args):
            self.spawn(name, args)
            worker = self.session.workers[name]
            worker.stdin = io.BytesIO()
            worker.wait.side_effect = [subprocess.TimeoutExpired("restore", 180)] * 2 + [0]

        self.session.spawn.side_effect = stalled
        with self.assertRaises(SessionIssue) as failure:
            self.session.restore(self.cli, self.target)
        self.assertEqual(failure.exception.action, "Retry stop")
        self.assertEqual(set(self.session.workers), {"restore"})
        with self.assertRaises(ValueError):
            self.session.restore(self.cli, self.target)
        record.write_text('{"active":false}')
        self.session.stop()
        self.session.spawn.assert_called_once()
        self.assertFalse(self.session.workers)

    def test_pending_bridge_restoration_stops_all_workers_and_blocks_restart(self):
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"
        self.session.start(self.cli, self.target, self.status)
        self.session.bridge.mkdir()
        (self.session.bridge / "session.json").write_text('{"active": true}')
        stopped = []
        for name, process in self.session.workers.items():
            process.stdin.closed = False
            process.wait.side_effect = lambda timeout, name=name: stopped.append((name, timeout))

        with self.assertRaises(SessionIssue) as pending:
            self.session.stop()
        self.assertEqual(pending.exception.action, "Restore MuMu")
        self.assertEqual(stopped, [("bridge", 180), ("cdn", 30), ("game", 30)])
        self.assertFalse(self.session.workers)
        self.assertIsNone(self.session.panel_port)
        self.assertIsNone(self.session.game_device)

        self.session.spawn.reset_mock()
        with self.assertRaises(SessionIssue) as blocked:
            self.play()
        self.assertEqual(blocked.exception.action, "Restore MuMu")
        self.session.spawn.assert_not_called()

    def test_service_timeout_names_the_log_and_never_opens_android(self):
        self.device.adb.return_value = b"versionName=3.57.0\nversionCode=431"
        for stage, log in enumerate(("game", "cdn", "bridge")):
            with (
                self.subTest(log=log),
                patch.object(
                    self.session,
                    "wait_for",
                    side_effect=[None] * stage + [TimeoutError("timed out")],
                ),
            ):
                with self.assertRaises(SessionIssue) as failure:
                    self.play()
                self.assertEqual(failure.exception.action, "Open log")
                self.assertEqual(failure.exception.log, self.session.logs / (log + ".log"))
                self.assertFalse(self.session.workers)
                self.assertIsNone(self.session.panel_port)
        self.assertTrue(all(call.args[1] == "dumpsys" for call in self.device.adb.call_args_list))


class LauncherDeviceTests(unittest.TestCase):
    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_confirmed_update_replaces_the_package_and_checks_the_new_build(self, connect):
        device = connect.return_value
        older = b"versionName=3.57.0\nversionCode=431"
        device.adb.side_effect = [
            b"package:/installed/base.apk",
            older,
            b"Performing Streamed Install\nSuccess\n",
            b"versionName=3.58.0\nversionCode=433",
        ]
        files = ["base.apk", "arm64.apk"]
        with patch("guardian_tales.content.dump_import.inspect_apks") as inspect:
            result = install_apks("cli", (2, "Test"), files, version="3.58.0", allow_update=True)
        inspect.assert_called_once_with(files, expected_version="3.58.0")
        device.adb.assert_any_call("install-multiple", "-r", "--pkg", PACKAGE, *files)
        self.assertEqual(
            [c.args[0] for c in device.adb.call_args_list],
            ["shell", "shell", "install-multiple", "shell"],
        )
        self.assertIn("updated and verified", result)

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_update_requires_approval_and_never_downgrades_or_replaces_unknown_builds(
        self, connect
    ):
        device = connect.return_value
        cases = (
            (b"versionName=3.57.0\nversionCode=431", "3.58.0", False, "Update game"),
            (b"versionName=3.58.0\nversionCode=433", "3.57.0", True, "Refresh MuMu"),
            (b"versionName=3.57.0\nversionCode=430", "3.58.0", True, "Refresh MuMu"),
        )
        for build, version, approved, action in cases:
            with (
                self.subTest(build=build, version=version),
                self.assertRaises(SessionIssue) as error,
            ):
                device.adb.reset_mock()
                device.adb.side_effect = [b"package:/installed/base.apk", build]
                install_apks(
                    "cli", (2, "Test"), ["base.apk"], version=version, allow_update=approved
                )
            self.assertEqual(error.exception.action, action)
            self.assertEqual([c.args[0] for c in device.adb.call_args_list], ["shell", "shell"])

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_failed_updates_keep_the_install_and_surface_the_reason(self, connect):
        device = connect.return_value
        older = b"versionName=3.57.0\nversionCode=431"
        for outcome, message in (
            (RuntimeError("adb: INSTALL_FAILED_UPDATE_INCOMPATIBLE"), "signature"),
            (b"Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]", "insufficient storage"),
            (b"Success", "could not verify"),
        ):
            device.adb.reset_mock()
            device.adb.side_effect = [b"package:/installed/base.apk", older, outcome, older]
            with (
                self.subTest(message=message),
                patch("guardian_tales.content.dump_import.inspect_apks"),
                self.assertRaisesRegex(ValueError, message),
            ):
                install_apks("cli", (2, "Test"), ["base.apk"], version="3.58.0", allow_update=True)
            self.assertEqual(
                [c.args[0] for c in device.adb.call_args_list if c.args[0] != "shell"], ["install"]
            )

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_drive_archive_installs_base_and_split_together(self, connect):
        installed = []

        def adb(*args, **kwargs):
            if args[:2] == ("shell", "pm"):
                return b""
            if args[0] == "install-multiple":
                self.assertEqual(args[1:3], ("--pkg", "com.kakaogames.gdts"))
                installed.extend(map(Path, args[3:]))
                self.assertEqual([p.read_bytes() for p in installed], [b"base", b"arm64"])
                return b"Success"
            return b"versionName=3.57.0\nversionCode=431 minSdk=28"

        connect.return_value.adb.side_effect = adb
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "guardian tales 3.57.0.APKS"
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("split_config.arm64_v8a.apk", b"arm64")
                archive.writestr("metadata.json", b"{}")
                archive.writestr("base.apk", b"base")
            with patch("guardian_tales.content.dump_import.inspect_apks") as inspect:
                self.assertIn("verified", install_apks("cli", (2, "Test"), [str(bundle)]))
                self.assertEqual(inspect.call_args.kwargs["expected_version"], "3.57.0")
        self.assertEqual(len(installed), 2)
        self.assertFalse(any(p.exists() for p in installed))

    def test_multiple_variants_or_mixed_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "game.apks"
            with zipfile.ZipFile(bundle, "w") as archive:
                archive.writestr("one/base.apk", b"first")
                archive.writestr("two/base.apk", b"second")
            for selection in ([bundle], [bundle, "loose.apk"]):
                with self.subTest(selection=selection), self.assertRaises(ValueError):
                    with apk_files(selection):
                        self.fail("An ambiguous set reached the install step")

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_existing_install_is_verified_and_retained(self, connect):
        device = connect.return_value
        device.adb.side_effect = [
            b"package:/installed/base.apk",
            b"versionName=3.57.0\nversionCode=431 minSdk=28",
        ]
        self.assertIn("already installed", install_apks("cli", (2, "Test"), ["base.apk"]))
        self.assertEqual([call.args[0] for call in device.adb.call_args_list], ["shell", "shell"])

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_missing_game_installs_selected_split_set_and_checks_build(self, connect):
        device = Mock()
        connect.return_value = device
        device.adb.side_effect = [b"", b"Success", b"versionName=3.57.0\nversionCode=431 minSdk=28"]
        with patch("guardian_tales.content.dump_import.inspect_apks"):
            install_apks("cli", (2, "Test"), ["base.apk", "arm64.apk"])
        device.adb.assert_any_call(
            "install-multiple", "--pkg", "com.kakaogames.gdts", "base.apk", "arm64.apk"
        )

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_kr_installs_only_its_matching_package_and_never_upgrades_global(self, connect):
        device = connect.return_value
        package = "com.kakaogames.gdtskr"
        files = ["base.apk", "arm64.apk"]
        device.adb.side_effect = [b"", b"Success", b"versionName=3.59.0\nversionCode=435"]
        with patch("guardian_tales.content.dump_import.inspect_apks") as inspect:
            install_apks("cli", (2, "Test"), files, version="3.59.0")
        device.adb.assert_any_call("shell", "pm", "path", package, check=False)
        device.adb.assert_any_call("install-multiple", "--pkg", package, *files)
        inspect.assert_called_once_with(files, expected_version="3.59.0")
        device.adb.reset_mock()
        device.adb.side_effect = [
            b"package:/installed/base.apk",
            b"versionName=3.58.0\nversionCode=433",
        ]
        with self.assertRaises(SessionIssue) as mismatch:
            install_apks("cli", (2, "Test"), files, version="3.59.0", allow_update=True)
        self.assertEqual(mismatch.exception.action, "Refresh MuMu")
        self.assertEqual([c.args[0] for c in device.adb.call_args_list], ["shell", "shell"])

    @patch("guardian_tales.launcher.mumu.connect_device")
    def test_mismatched_selection_is_rejected_before_install(self, connect):
        device = connect.return_value
        device.adb.return_value = b""
        with (
            patch(
                "guardian_tales.content.dump_import.inspect_apks",
                side_effect=ValueError("Mismatched game files"),
            ) as inspect,
            self.assertRaisesRegex(ValueError, "Mismatched game files"),
        ):
            install_apks("cli", (2, "Test"), ["old.apk"], version="3.58.0")
        inspect.assert_called_once_with(["old.apk"], expected_version="3.58.0")
        device.adb.assert_called_once_with("shell", "pm", "path", PACKAGE, check=False)
