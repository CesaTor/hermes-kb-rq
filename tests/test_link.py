"""The plugin link into a bot profile, where the platform refuses symlinks."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from knowledge import files as fs

REFUSED = OSError(1314, "privilegio richiesto dal client")


class LinkDirectory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source = base / "plugin"
        (self.source / "desktop").mkdir(parents=True)
        (self.source / "plugin.yaml").write_text("name: hermes-kb\n", encoding="utf-8")
        (self.source / "desktop" / "plugin.js").write_text("// pagina\n", encoding="utf-8")
        self.target = base / "profile" / "plugins" / "hermes-kb"
        self.target.parent.mkdir(parents=True)

    def test_a_refused_symlink_still_leaves_the_plugin_readable(self):
        """Windows senza Developer Mode: al bot serve comunque il plugin."""
        with mock.patch.object(Path, "symlink_to", side_effect=REFUSED):
            kind = fs.link_directory(self.source, self.target)
        self.assertIn(kind, {"junction", "copy"})
        self.assertTrue((self.target / "plugin.yaml").is_file())
        self.assertTrue((self.target / "desktop" / "plugin.js").is_file())

    def test_the_link_reaches_the_plugin_wherever_the_platform_allows_it(self):
        kind = fs.link_directory(self.source, self.target)
        self.assertIn(kind, {"symlink", "junction", "copy"})
        self.assertTrue((self.target / "desktop" / "plugin.js").is_file())
        if kind == "symlink":
            self.assertTrue(fs.linked(self.target))

    def test_an_existing_target_is_never_overwritten_silently(self):
        self.target.mkdir()
        (self.target / "mio.txt").write_text("roba dell'utente\n", encoding="utf-8")
        refusal = mock.patch.object(Path, "symlink_to", side_effect=REFUSED)
        with refusal, self.assertRaises(OSError):
            fs.link_directory(self.source, self.target)
        self.assertEqual((self.target / "mio.txt").read_text(encoding="utf-8"), "roba dell'utente\n")

    def test_a_copy_is_frozen_a_link_follows_the_plugin(self):
        with mock.patch.object(Path, "symlink_to", side_effect=REFUSED):
            kind = fs.link_directory(self.source, self.target)
        (self.source / "plugin.yaml").write_text("name: hermes-kb\nversion: 2\n", encoding="utf-8")
        text = (self.target / "plugin.yaml").read_text(encoding="utf-8")
        if kind == "copy":
            self.assertNotIn("version: 2", text)
        else:
            self.assertIn("version: 2", text)


if __name__ == "__main__":
    unittest.main()
