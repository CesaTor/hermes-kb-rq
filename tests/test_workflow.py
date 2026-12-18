import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

import demo
from knowledge import files as fs
from knowledge import library as lib
from knowledge import revisions as rev


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.it = folder / 'KB'
        self.operator = folder / 'operatore'
        self.local = folder / 'local'
        self.admin = folder / 'admin'
        self.it.mkdir()
        self.operator.mkdir()
        with patch('builtins.print'):
            fixtures.seed(self.it, self.operator)
        self.personal = self.operator / 'Martina'
        self.bot = 'vendite'
        self.skill = 'vendite-preventivo'
        self.mock = patch.object(lib, 'root', return_value=self.local)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.config_patch = patch.object(
            lib, 'config_path', return_value=self.local / 'config.yaml'
        )
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        lib.connect([str(self.operator)], personal=str(self.personal))
        self.cfg = lib.connection()
        self.folder = lib.bot_folders(self.cfg)[self.bot]
        self.src, self.version, self.contents, _ = lib.current(self.folder)
        self.st = {'version': self.version, 'files': self.contents}
        local = lib.store(self.bot)
        shutil.copytree(self.src / 'skills', lib.official(self.bot, self.st))
        fs.save(local / 'profile.json', self.st)

    def edit(self, text):
        rev.prepare(self.bot, self.skill, self.st)
        with (rev.active(self.bot, self.skill) / 'SKILL.md').open('a') as f:
            f.write('\n' + text + '\n')
        rev.capture(self.cfg, self.bot, self.skill, self.st)
        return rev.heads(self.bot)[self.skill]

    def as_it(self):
        return patch.object(lib, 'root', return_value=self.admin)

    def exchange(self):
        with patch('builtins.print'):
            fixtures.exchange(self.it, self.operator)

    def confirm(self, ident, publish=False):
        with self.as_it():
            lib.connect([str(self.it)], operators=str(self.it / 'Operatori'))
            selected = rev.review('martina', self.bot, self.skill, ident)
            result = rev.close('martina', self.bot, self.skill, ident, selected['version'], selected['digest'], selected['official_digest'], publish)
        return result

    def test_latest_archive_wait_and_stale_review(self):
        first = self.edit('Prima modifica.')
        second = self.edit('Seconda modifica.')
        self.exchange()
        with self.as_it():
            lib.connect([str(self.it)], operators=str(self.it / 'Operatori'))
            rows = rev.proposals()['proposals']
            self.assertEqual([x['revision'] for x in rows], [second])
        third = self.edit('Terza modifica dopo apertura della proposta.')
        self.assertEqual(self.confirm(second, publish=True)['version'], '1.0.1')
        self.exchange()
        rev.flush(self.cfg, self.bot, self.st)
        self.assertEqual(rev.heads(self.bot)[self.skill], third)
        self.assertTrue(rev.active(self.bot, self.skill).exists())
        self.assertTrue((self.it / 'Operatori' / 'Martina' / 'storico' / self.bot / 'gestite' / self.skill / first).is_dir())
        self.confirm(third)
        self.exchange()
        rev.flush(self.cfg, self.bot, self.st)
        self.assertTrue(rev.active(self.bot, self.skill).exists())
        rev.flush(self.cfg, self.bot, {'version': '1.0.1', 'files': self.contents})
        self.assertFalse(rev.active(self.bot, self.skill).exists())
        self.assertEqual(rev.heads(self.bot), {})
        published = self.it / 'Vendite' / '_azienda_' / 'bots' / self.bot
        self.assertIn('Seconda modifica.', (published / 'skills' / self.skill / 'SKILL.md').read_text())
        self.assertIn('1.0.1', (published / 'distribution.yaml').read_text())
        with self.as_it():
            self.assertEqual(rev.proposals()['proposals'], [])

    def test_partial_archive_and_version_wait(self):
        ident = self.edit('Attesa della pubblicazione.')
        self.exchange()
        self.confirm(ident, publish=True)
        a = rev.history(self.personal, self.bot)
        archived = a / 'gestite' / self.skill / ident
        archived.mkdir(parents=True)
        deposited = a / 'skills' / self.skill / ident
        shutil.rmtree(deposited)
        rev.flush(self.cfg, self.bot, self.st)
        self.assertTrue(rev.active(self.bot, self.skill).exists())
        self.assertTrue(deposited.exists())
        shutil.rmtree(archived)
        self.exchange()
        rev.flush(self.cfg, self.bot, self.st)
        self.assertTrue(rev.active(self.bot, self.skill).exists())
        rev.flush(self.cfg, self.bot, {'version': '1.0.1', 'files': self.contents})
        self.assertFalse(rev.active(self.bot, self.skill).exists())

    def test_new_skill_archive_and_offline_retry(self):
        self.skill = 'nuova-skill'
        dest = rev.active(self.bot, self.skill)
        dest.mkdir(parents=True)
        (dest / 'SKILL.md').write_text('---\nname: nuova-skill\ndescription: Di prova\n---\n# Skill nuova\n')
        with patch.object(rev, 'deliver', side_effect=OSError('offline')), self.assertRaises(OSError):
            rev.capture(self.cfg, self.bot, self.skill, self.st)
        ident = rev.heads(self.bot)[self.skill]
        rev.flush(self.cfg, self.bot, self.st)
        self.exchange()
        self.confirm(ident)
        self.exchange()
        rev.flush(self.cfg, self.bot, self.st)
        self.assertFalse(dest.exists())
        self.assertTrue(rev.journal(self.bot, self.skill, ident).exists())

    def test_partial_publish_and_duplicate_department(self):
        manifest = self.folder / 'distribution.yaml'
        manifest.write_text(manifest.read_text().replace('1.0.0', '1.0.2'))
        chosen, version, _, warnings = lib.current(self.folder)
        self.assertIsNone(chosen)
        self.assertTrue(warnings)
        self.assertEqual(version, '')
        duplicate = self.operator.parent / 'Altro nome'
        shutil.copytree(self.operator / 'Vendite', duplicate)
        with self.assertRaises(fs.KBError):
            lib.bot_folders({'roots': [str(self.operator), str(duplicate)]})
        with self.assertRaises(fs.KBError):
            fs.child(self.src, '..')
        with self.assertRaises(fs.KBError):
            rev.proposals()

    def test_prepared_no_edit_not_published(self):
        rev.prepare(self.bot, self.skill, self.st)
        rev.capture(self.cfg, self.bot, self.skill, self.st)
        self.assertEqual(rev.heads(self.bot), {})
        rev.clean_prepared(self.bot)
        self.assertFalse(rev.active(self.bot, self.skill).exists())

    def test_lock_excludes_other_operation(self):
        path = self.local / 'check.lock'
        with fs.lock(path):
            self.assertIsNone(fs.acquire(path))
        with fs.lock(path):
            pass

    def publish(self, text):
        """IT publishes and seals a new version in its own view, then the cloud syncs it."""
        published = self.it / 'Vendite' / '_azienda_' / 'bots' / self.bot
        manifest = published / 'distribution.yaml'
        manifest.write_text(manifest.read_text().replace('1.0.0', '1.0.1'))
        (published / 'skills' / self.skill / 'SKILL.md').write_text(
            f'---\nname: {self.skill}\ndescription: Di prova\n---\n\n# Preventivo\n\n{text}\n')
        with self.as_it():
            lib.seal(self.bot, [str(self.it)])
            lib.connect([str(self.it)], operators=str(self.it / 'Operatori'))
            _, version, contents, issues = lib.current(published)
        self.assertFalse(issues, issues)
        fixtures.sync_tree(published, self.folder)
        return {'version': version, 'files': contents}

    def provision(self, release):
        lib.profile(self.bot).mkdir(parents=True, exist_ok=True)
        with patch.object(lib, 'run', fixtures.fake_cli), patch.object(lib, 'seed_model'):
            return lib.provision(self.bot, self.folder, release['files'])

    def test_an_abandoned_preparation_does_not_hide_a_release(self):
        # skills.write_approval can leave `active` identical to the outgoing official.
        rev.prepare(self.bot, self.skill, self.st)
        self.assertTrue(rev.active(self.bot, self.skill).is_dir())
        self.assertEqual(self.provision(self.publish('Istruzioni nuove.')), 'aggiornato')
        self.assertFalse(rev.active(self.bot, self.skill).exists())
        self.assertEqual(lib.managed(self.bot)['version'], '1.0.1')

    def test_a_real_variant_survives_a_release(self):
        self.edit('Modifica vera.')
        self.assertEqual(self.provision(self.publish('Istruzioni nuove.')), 'aggiornato')
        self.assertTrue(rev.active(self.bot, self.skill).is_dir())

    def test_a_busy_bot_is_not_a_blocked_bot(self):
        lock = fs.acquire(lib.store(self.bot) / 'turn.lock')
        self.assertIsNotNone(lock)
        if lock is not None:
            self.addCleanup(lock.close)
        self.assertIsNone(fs.acquire(lib.store(self.bot) / 'turn.lock'))
        self.assertEqual(lib.turn_block(self.bot), '')
        fs.save(lib.store(self.bot) / 'install.json', {'version': '1.0.0', 'error': 'cartella non disponibile'})
        self.assertIn('cartella non disponibile', lib.turn_block(self.bot))

    def test_the_alignment_waits_for_an_open_turn(self):
        lock = fs.acquire(lib.store(self.bot) / 'turn.lock')
        self.assertIsNotNone(lock)
        if lock is not None:
            self.addCleanup(lock.close)
        with patch.object(lib, 'run', fixtures.fake_cli), patch.object(lib, 'seed_model'):
            rows = lib.reconcile()['results']
        row = next(r for r in rows if r['bot'] == self.bot)
        self.assertEqual(row['status'], 'in uso')
        self.assertTrue(row['warnings'])
        self.assertEqual(lib.managed(self.bot)['version'], '1.0.0')

    def test_cloud_metadata_is_not_part_of_the_package(self):
        (self.folder / 'desktop.ini').write_text('x')
        (self.folder / 'skills' / self.skill / '._SKILL.md').write_text('x')
        chosen, version, _, issues = lib.current(self.folder)
        self.assertTrue(chosen, issues)
        self.assertEqual(version, '1.0.0')

    def test_an_unexpected_file_is_named(self):
        (self.folder / 'skills' / self.skill / 'extra.md').write_text('x')
        chosen, _, _, issues = lib.current(self.folder)
        self.assertIsNone(chosen)
        self.assertTrue(any('extra.md' in issue for issue in issues), issues)

    def test_status_reports_the_variant_in_use(self):
        ident = self.edit('Testo nuovo.')
        self.assertEqual(rev.variants(self.cfg, self.bot, self.st),
                         [{'skill': self.skill, 'revision': ident, 'base': '1.0.0', 'pending': True}])
        self.exchange()
        self.confirm(ident)
        self.exchange()
        self.assertFalse(rev.variants(self.cfg, self.bot, self.st)[0]['pending'])

    def test_dashboard_contract(self):
        import fastapi
        from fastapi import Request
        from fastapi.testclient import TestClient
        # Load the file like Hermes's dashboard loader, without importing it as a plugin package.
        spec = importlib.util.spec_from_file_location('test_kb_dashboard', Path(demo.__file__).parent / 'dashboard/plugin_api.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        app = fastapi.FastAPI()

        @app.middleware("http")
        async def principal(request: Request, call_next):
            if identity := request.headers.get("test-authenticated-home"):
                request.state.native_http_principal = {"profile_id": identity}
            return await call_next(request)

        app.include_router(module.router)
        with patch.dict(os.environ, {"HERMES_DISTRIBUTION": "reagent"}), \
                patch.object(module.library, 'root', return_value=self.local.resolve()), \
                TestClient(app, headers={"test-authenticated-home": str(self.local.resolve())}) as client:
            self.assertEqual(client.get('/state').json()['connection']['operator'], 'martina')
            self.assertEqual(client.get('/proposals').status_code, 400)
            self.assertEqual(client.post('/close', json={}).status_code, 422)
            self.assertEqual(
                client.get('/state', headers={"test-authenticated-home": ""}).status_code,
                403,
            )


class PluginSource(unittest.TestCase):
    def test_falls_back_to_the_installed_plugin_when_the_root_has_none(self):
        # Hermes may install a plugin inside profiles/<name>/plugins, not in <root>/plugins.
        with tempfile.TemporaryDirectory() as name, patch.object(lib, 'root', return_value=Path(name)):
            source = lib.plugin_source()
            self.assertTrue(source.is_dir(), source)
            self.assertEqual(source, Path(__file__).resolve().parents[1])
            self.assertTrue((source / 'plugin.yaml').is_file())


class Documentation(unittest.TestCase):
    STATUSES = ('allineato', 'installato', 'aggiornato', 'reinstallato', 'in uso',
                'non applicato', 'sorgente non pronta', 'non offerto; conservato')

    def root(self):
        return Path(__file__).resolve().parents[1]

    def test_every_status_is_documented(self):
        readme = (self.root() / 'README.md').read_text(encoding='utf-8')
        self.assertEqual([s for s in self.STATUSES if f'`{s}`' not in readme], [])

    def test_the_code_reports_no_other_status(self):
        source = (self.root() / 'knowledge/library.py').read_text(encoding='utf-8')
        used = set(re.findall(r'status="([^"]+)"', source))
        self.assertLessEqual(used, set(self.STATUSES), sorted(used - set(self.STATUSES)))


class Sealing(unittest.TestCase):
    def test_seal_writes_the_manifest_and_refuses_a_second_seal(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name) / 'KB'
            folder = root / 'Vendite' / '_azienda_'
            release = folder / 'bots' / 'vendite'
            (release / 'skills' / 'demo').mkdir(parents=True)
            (folder / 'reparto.yaml').write_text('reparto_id: vendite\n')
            (release / 'distribution.yaml').write_text('name: vendite\nversion: "1.0.0"\n')
            (release / 'SOUL.md').write_text('# Vendite\n')
            (release / 'skills/demo/SKILL.md').write_text('---\nname: demo\ndescription: Demo\n---\n# Demo\n')
            with patch.object(lib, 'root', return_value=Path(name) / 'home'):
                (root / 'Operatori').mkdir()
                self.assertEqual(lib.seal('vendite', [str(root / 'Vendite')])['files'], 3)
                with self.assertRaises(fs.KBError):
                    lib.seal('vendite', [str(root / 'Vendite')])
                (release / 'SOUL.md').write_text('# Vendite v1.0.0\n')
                chosen, _, _, issues = lib.current(folder / 'bots' / 'vendite')
                self.assertIsNone(chosen)
                self.assertTrue(any('Copia incompleta' in issue for issue in issues), issues)


class ModelSeeding(unittest.TestCase):
    def world(self, models):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        root = Path(folder) / 'home'
        root.mkdir()
        (root / 'config.yaml').write_text(
            'model:\n  default: altro-modello\n  provider: custom:requrv\n  base_url: https://hive.example/v1\n'
            'providers:\n  requrv:\n    name: ReQurv\n    api: https://hive.example/v1\n    api_key: segreta\n'
            '    models:\n' + ''.join(f'      {m}: {{}}\n' for m in models) +
            'agent:\n  reasoning_effort: high\nother: keep\nauth:\n  mode: codex\n', encoding='utf-8')
        (root / 'plugins' / 'model-providers' / 'requrv').mkdir(parents=True)
        (root / 'plugins' / 'model-providers' / 'requrv' / 'plugin.yaml').write_text('name: requrv\n')
        profile = root / 'profiles' / 'vendite'
        profile.mkdir(parents=True)
        (profile / 'config.yaml').write_text('agent:\n  max_turns: 9\n', encoding='utf-8')
        return root, profile

    def test_the_model_and_effort_are_copied_once(self):
        root, profile = self.world(['altro-modello', 'requrv-small-3.8'])
        with patch.object(lib, 'root', return_value=root):
            lib.seed_model('vendite')
        config = lib.yaml_at(profile / 'config.yaml')
        self.assertEqual(config['model']['default'], 'requrv-small-3.8')
        self.assertEqual(config['model']['provider'], 'custom:requrv')
        self.assertEqual(config['providers']['requrv']['api_key'], 'segreta')
        self.assertEqual(config['agent'], {'max_turns': 9, 'reasoning_effort': 'medium'})
        self.assertNotIn('other', config)
        self.assertTrue((profile / 'plugins/model-providers/requrv').is_symlink())
        (profile / 'config.yaml').write_text('model:\n  default: scelto-dall-utente\n  provider: custom:requrv\n', encoding='utf-8')
        with patch.object(lib, 'root', return_value=root):
            lib.seed_model('vendite')
        self.assertEqual(lib.yaml_at(profile / 'config.yaml')['model']['default'], 'scelto-dall-utente')

    def test_a_provider_without_the_known_model_keeps_the_root_default(self):
        root, profile = self.world(['altro-modello'])
        with patch.object(lib, 'root', return_value=root):
            lib.seed_model('vendite')
        self.assertEqual(lib.yaml_at(profile / 'config.yaml')['model']['default'], 'altro-modello')
