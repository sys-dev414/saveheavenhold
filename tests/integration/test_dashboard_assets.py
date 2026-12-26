# SPDX-License-Identifier: Apache-2.0
"""Check the dashboard's public module graph without a browser or local save."""

import re
import unittest
from graphlib import TopologicalSorter
from html.parser import HTMLParser

from guardian_tales.inventory_panel import routes as inventory
from guardian_tales.panel_common.views import CSS, JS
from guardian_tales.web_panel import routes as modes


class PageAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = {}

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "script" and "src" in values:
            self.assets[values["src"]] = JS
        if tag == "link" and values.get("rel") == "stylesheet":
            self.assets[values["href"]] = CSS


class DashboardAssetTests(unittest.TestCase):
    def test_registered_modules_and_styles_are_reachable(self):
        # The handlers share one origin, so a duplicate URL would shadow a file.
        self.assertFalse(modes.FILES.keys() & inventory.FILES.keys())
        files = {**modes.FILES, **inventory.FILES}
        pages = [
            modes.render_page(mode, instance="test-session", show_brand=True)
            for mode in modes.MODES
        ]
        pages.extend(
            inventory.render_page(slug, instance="test-session") for slug in inventory.TITLES
        )
        graph = {}
        for page in pages:
            self.assertEqual(page.count(b'data-panel-instance="test-session"'), 1)
            html = PageAssets()
            html.feed(page.decode())
            self.assertIn("/backend.js", html.assets)
            self.assertIn("/dashboard.css", html.assets)
            todo = list(html.assets.items())
            while todo:
                url, mime = todo.pop()
                self.assertIn(url, files)
                path, kind = files[url]
                self.assertEqual(kind, mime, url)
                if url in graph:
                    continue
                source = path.read_text(encoding="utf-8")
                # Static imports, lazy import("...") and CSS @import url("...").
                pattern = (
                    r"""(?:^\s*import\s+(?:\{[^}]*\}\s+from\s+)?|\bimport\(\s*)["']([^"']+)["']"""
                    if mime == JS
                    else r"""@import\s+url\(["']([^"']+)["']"""
                )
                dependencies = re.findall(pattern, source, re.MULTILINE)
                graph[url] = dependencies
                todo.extend((dep, mime) for dep in dependencies)
        self.assertEqual(set(graph), set(files))
        TopologicalSorter(graph).prepare()  # Raises CycleError on circular imports.
