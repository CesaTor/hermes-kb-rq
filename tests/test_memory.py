"""La memoria dei bot gestiti: copiata nello storico dell'operatore, mai altrove."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

from knowledge import files as fs
from knowledge import library as lib
from knowledge import memory as mem


class Memoria(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.it, self.operator = folder / 'KB', folder / 'operatore'
        self.local, self.admin = folder / 'local', folder / 'admin'
        self.it.mkdir()
        self.operator.mkdir()
        with patch('builtins.print'):
            fixtures.seed(self.it, self.operator)
        self.personal = self.operator / 'Martina'
        self.mock = patch.object(lib, 'root', return_value=self.local)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.config_patch = patch.object(
            lib, 'config_path', return_value=self.local / 'config.yaml'
        )
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        lib.connect([str(self.operator)], personal=str(self.personal))
        self.bot = 'vendite'
        fs.save(lib.store(self.bot) / 'profile.json', {'version': '1.0.0', 'files': {}})
        self.home = lib.profile(self.bot)
        (self.home / 'memories').mkdir(parents=True)
        self.cfg = lib.connection()
        # connect() risolve i percorsi (/private/var su macOS)
        self.snapshot = Path(self.cfg['personal']) / 'storico' / self.bot / 'memoria'

    def write(self, name, text):
        (self.home / 'memories' / name).write_text(text, encoding='utf-8')

    def test_saves_the_memory_of_a_bot_we_installed(self):
        self.write('MEMORY.md', '- fatto uno\n')
        self.write('USER.md', 'preferisce risposte brevi\n')
        self.assertEqual(mem.save(self.cfg, self.bot), self.snapshot)
        self.assertEqual((self.snapshot / 'MEMORY.md').read_text(encoding='utf-8'), '- fatto uno\n')
        self.assertEqual((self.snapshot / 'USER.md').read_text(encoding='utf-8'), 'preferisce risposte brevi\n')
        marker = fs.read(self.snapshot / 'memoria.json')
        self.assertEqual(marker['operator'], 'martina')
        self.assertEqual(marker['bot'], 'vendite')
        self.assertIn('MEMORY.md', marker['files'])

    def test_identical_memory_is_not_written_again(self):
        self.write('MEMORY.md', '- fatto\n')
        self.assertIsNotNone(mem.save(self.cfg, self.bot))
        before = (self.snapshot / 'memoria.json').stat().st_mtime_ns
        self.assertIsNone(mem.save(self.cfg, self.bot))
        self.assertEqual((self.snapshot / 'memoria.json').stat().st_mtime_ns, before)

    def test_an_empty_profile_does_not_erase_the_last_copy(self):
        self.write('MEMORY.md', '- fatto\n')
        mem.save(self.cfg, self.bot)
        (self.home / 'memories/MEMORY.md').write_text('', encoding='utf-8')
        self.assertIsNone(mem.save(self.cfg, self.bot))
        self.assertEqual((self.snapshot / 'MEMORY.md').read_text(encoding='utf-8'), '- fatto\n')

    def test_a_profile_we_did_not_install_is_never_saved(self):
        other = self.home.parent / 'altro'
        (other / 'memories').mkdir(parents=True)
        (other / 'memories/MEMORY.md').write_text('- x\n', encoding='utf-8')
        self.assertIsNone(mem.save(self.cfg, 'altro'))
        self.assertFalse((self.personal / 'storico' / 'altro').exists())

    def test_a_missing_personal_folder_creates_nothing(self):
        self.write('MEMORY.md', '- fatto\n')
        stashed = self.personal.with_name('Martina-non-scaricata')
        self.personal.rename(stashed)
        try:
            self.assertIsNone(mem.save(self.cfg, self.bot))
            self.assertFalse(stashed.joinpath('storico', self.bot, 'memoria').exists())
        finally:
            stashed.rename(self.personal)

    def test_the_it_view_keeps_no_memory(self):
        self.write('MEMORY.md', '- fatto\n')
        with patch.object(lib, 'root', return_value=self.admin):
            lib.connect([str(self.it)], operators=str(self.it / 'Operatori'))
            cfg = lib.connection()
            self.assertNotIn('personal', cfg)
            self.assertIsNone(mem.save(cfg, self.bot))
        self.assertFalse((self.it / 'Operatori/Martina/storico' / self.bot / 'memoria').exists())


if __name__ == '__main__':
    unittest.main()
