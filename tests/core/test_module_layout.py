# SPDX-License-Identifier: Apache-2.0
"""Compatibility of historical imports and module commands across the package layout."""

import subprocess
import sys
import textwrap
import unittest


class ModuleLayoutTests(unittest.TestCase):
    def fresh_python(self, *args):
        result = subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_package_startup_is_lazy_and_aliases_survive_cache_invalidation(self):
        self.fresh_python(
            "-c",
            textwrap.dedent("""
                import importlib
                import importlib.util
                import sys
                from guardian_tales import _compat

                assert not set(_compat._TARGETS.values()).intersection(sys.modules)
                importlib.invalidate_caches()
                for historical, canonical in _compat._TARGETS.items():
                    assert importlib.import_module(historical) is importlib.import_module(canonical), historical
                assert importlib.util.find_spec("guardian_tales.missing_module") is None
                """),
        )

    def test_both_import_orders_share_patches_and_the_canonical_spec(self):
        self.fresh_python(
            "-c",
            textwrap.dedent("""
                from importlib import reload
                from unittest.mock import patch

                from guardian_tales.runtime import packet_reader as canonical
                from guardian_tales import packet_reader as historical
                import guardian_tales.state_lock as lock
                from guardian_tales.runtime import state_lock

                assert historical is canonical and lock is state_lock
                original = canonical.MAX_PACKET
                with patch("guardian_tales.packet_reader.MAX_PACKET", 7):
                    assert canonical.MAX_PACKET == 7
                assert canonical.MAX_PACKET == original
                assert reload(historical) is canonical
                assert historical.__spec__.name == "guardian_tales.runtime.packet_reader"
                """),
        )

    def test_documented_flat_module_command(self):
        help_text = self.fresh_python("-m", "guardian_tales.classic_coop_bundle", "--help")
        self.assertIn("source", help_text)
        self.assertIn("output", help_text)

    def test_village_exports_shared_limits_and_strict_validation(self):
        from guardian_tales.core import limits
        from guardian_tales.core.validation import integer
        from guardian_tales.inventory import currencies
        from guardian_tales.settlement import village

        self.assertIs(village.integer, integer)
        self.assertEqual(
            (village.GOLD, village.SOUL_POINTS), (currencies.GOLD, currencies.SOUL_POINTS)
        )
        self.assertEqual((currencies.GOLD, currencies.SOUL_POINTS), (70001, 70012))
        self.assertEqual(
            (village.INT_MAX, village.MAX_REVISION, village.MAX_TIME),
            (limits.INT_MAX, limits.MAX_REVISION, limits.MAX_TIME),
        )
        self.assertEqual(
            (limits.INT_MAX, limits.MAX_REVISION, limits.MAX_TIME),
            (2**31 - 1, 2**63 - 1, 253402300799),
        )
        for value in (True, False, 1.0, "1", None, -1, 2**31):
            self.assertFalse(integer(value))
        self.assertTrue(integer(0))
        self.assertTrue(integer(2**31 - 1))
        self.assertTrue(integer(-1, 3, -1))
        self.assertFalse(integer(1, maximum=3, minimum=2))

    def test_editor_revision_checks_keep_numeric_and_text_tokens_separate(self):
        from guardian_tales.core.limits import INT_MAX
        from guardian_tales.web_panel.validation import require_revision

        for value in (0, 1, INT_MAX):
            require_revision({"revision": value}, "reload")
        for value in ("", "1", "opaque"):
            require_revision({"revision": value}, "reload", text=True)
        for text, invalid in ((False, [True, -1, INT_MAX + 1, "1", 1.0]), (True, [1, False])):
            for body in [None, [], {}, *({"revision": value} for value in invalid)]:
                with (
                    self.subTest(body=body, text=text),
                    self.assertRaisesRegex(ValueError, "reload"),
                ):
                    require_revision(body, "reload", text=text)

    def test_legacy_static_helpers_share_the_same_cache_and_writers(self):
        from guardian_tales.content import static_cache, static_tables
        from guardian_tales.core import atomic
        from guardian_tales.modes.guild import punchking_static, raid_static

        for name in (
            "compress",
            "decode",
            "digest",
            "record_bytes",
            "records",
            "source_tables",
            "MAX_STATIC",
        ):
            self.assertIs(getattr(raid_static, name), getattr(static_tables, name))
        self.assertIs(raid_static.selected_static_seed, static_cache.selected_static_seed)
        self.assertIs(raid_static.atomic_replace, atomic.atomic_replace)
        self.assertIs(punchking_static.atomic_replace, atomic.atomic_replace)
        self.assertIs(punchking_static.atomic_write, atomic.atomic_write)

    def test_archived_kamazone_calendar_does_not_load_the_season_editor(self):
        self.fresh_python(
            "-c",
            textwrap.dedent("""
                import sys
                from guardian_tales.modes.kamazone import kamazone_legacy, kamazone_calendar

                assert 'guardian_tales.modes.kamazone.kamazone' not in sys.modules
                from guardian_tales.modes.kamazone import kamazone
                for name in ('one', 'timestamp', 'FIELDS', 'REGION'):
                    assert getattr(kamazone, name) is getattr(kamazone_calendar, name)
                """),
        )
