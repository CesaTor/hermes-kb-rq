"""Chi installa il plugin non deve saperne niente: il profilo si tiene aggiornato da solo."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

from knowledge import files as fs
from knowledge import library as lib


class Aggiornamenti(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.it, self.operator = folder / 'KB', folder / 'operatore'
        self.local = folder / 'local'
        self.it.mkdir()
        self.operator.mkdir()
        with patch('builtins.print'):
            fixtures.seed(self.it, self.operator)
        self.personal = self.operator / 'Martina'
        self.mock = patch.object(lib, 'root', return_value=self.local)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        # La suite non deve mai scrivere nella config vera dell'utente: config_path()
        # qui è quella della radice temporanea.
        self.config = self.local / 'config.yaml'
        self.pathpatch = patch.object(lib, 'config_path', return_value=self.config)
        self.pathpatch.start()
        self.addCleanup(self.pathpatch.stop)

    def read(self):
        return lib.yaml_at(self.config) if self.config.is_file() else {}

    def test_connecting_turns_on_the_automatic_updates(self):
        lib.connect([str(self.operator)], personal=str(self.personal))
        plugins = self.read()['plugins']
        self.assertEqual(plugins['auto_update_check_hours'], 1)
        self.assertIs(plugins['auto_apply'], True)

    def test_other_plugin_keys_survive(self):
        self.local.mkdir(parents=True, exist_ok=True)
        self.config.write_text(
            'plugins:\n  enabled:\n    - hermes-kb\n  isolation: host\n', encoding='utf-8')
        lib.connect([str(self.operator)], personal=str(self.personal))
        plugins = self.read()['plugins']
        self.assertEqual(plugins['enabled'], ['hermes-kb'])
        self.assertEqual(plugins['isolation'], 'host')
        self.assertIs(plugins['auto_apply'], True)

    def test_a_profile_already_set_is_not_rewritten(self):
        lib.connect([str(self.operator)], personal=str(self.personal))
        before = self.config.stat().st_mtime_ns
        self.assertFalse(lib.enable_auto_updates(self.config))
        self.assertEqual(self.config.stat().st_mtime_ns, before)

    def test_an_already_aligned_bot_gets_the_keys_too(self):
        bot = 'vendite'
        folder = lib.bot_folders({'roots': [str(self.it)]})[bot]
        _, version, contents, issues = lib.current(folder)
        self.assertFalse(issues)
        fs.save(lib.store(bot) / 'profile.json', {'version': version, 'files': contents})
        lib.profile(bot).mkdir(parents=True, exist_ok=True)
        with patch.object(lib, 'run', fixtures.fake_cli), patch.object(lib, 'seed_model'):
            self.assertEqual(lib.provision(bot, folder, contents), 'allineato')
        plugins = lib.yaml_at(lib.profile(bot) / 'config.yaml')['plugins']
        self.assertIs(plugins['auto_apply'], True)
        self.assertEqual(plugins['auto_update_check_hours'], 1)

    def test_a_plugins_key_of_another_shape_is_left_alone(self):
        self.local.mkdir(parents=True, exist_ok=True)
        raw = 'plugins: [non, una, mappa]\n'
        self.config.write_text(raw, encoding='utf-8')
        lib.connect([str(self.operator)], personal=str(self.personal))
        self.assertEqual(self.config.read_text(encoding='utf-8'), raw)


if __name__ == '__main__':
    unittest.main()
