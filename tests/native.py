"""Exercise the installed plugin and native Hermes tools without a model or live home."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HERMES = Path(os.environ.get('HERMES_CHECKOUT', Path.home() / '.hermes/hermes-agent')).resolve()
sys.path.insert(0, str(PROJECT))
import fixtures


def render(folder):
    """Render the Desktop settings page with the checkout's React; visual QA stays manual."""
    node_modules = HERMES / 'apps/desktop/node_modules'
    module_dir = folder / 'node_modules'
    (module_dir / '@hermes/plugin-sdk').mkdir(parents=True)
    os.symlink(node_modules / 'react', module_dir / 'react')
    os.symlink(node_modules / 'react-dom', module_dir / 'react-dom')
    stub = ("import { createElement as e } from 'react'\n"
            "export const Button = ({ children, variant, loading, ...p }) => e('button', p, children)\n"
            "export const Input = ({ value, onChange, ...p }) => e('input', { ...p, value, onChange })\n")
    (module_dir / '@hermes/plugin-sdk/index.js').write_text(stub)
    (folder / 'sdk.mjs').write_text(stub)
    (folder / 'plugin.mjs').write_text((PROJECT / 'desktop/plugin.js').read_text().replace(
        "from '@hermes/plugin-sdk'", "from './sdk.mjs'"))
    (folder / 'render.mjs').write_text('''
import React from 'react'
import { renderToString } from 'react-dom/server'
import { writeFileSync } from 'node:fs'
import plugin from './plugin.mjs'
let page = null
const ctx = { registerSettingsPage: p => { page = p }, register: () => {}, files: { requestFolder: async () => ({ ok: false }) },
  storage: { get: () => false }, rest: async () => ({ connection: { roots: [] }, results: [] }) }
plugin.register(ctx)
if (plugin.id !== 'hermes-kb' || !page) throw new Error('registration')
const html = renderToString(React.createElement(page.render().type, { ctx, startup: Promise.resolve() }))
for (const text of ['Cartelle aziendali', 'Cartella personale', 'Controlla ora', 'Salva collegamento']) {
  if (!html.includes(text)) throw new Error('missing ' + text)
}
if (process.env.KB_RENDER_HTML) {
  writeFileSync(process.env.KB_RENDER_HTML, '<!doctype html><meta charset="utf-8"><title>Hermes KB</title><body>' + html)
  console.log('HTML: ' + process.env.KB_RENDER_HTML)
}
console.log('DESKTOP RENDER PASS')
''')
    result = subprocess.run(['node', str(folder / 'render.mjs')], text=True, capture_output=True, timeout=60)
    assert result.returncode == 0 and 'DESKTOP RENDER PASS' in result.stdout, result.stdout + result.stderr
    print('DESKTOP RENDER PASS')


def main():
    with tempfile.TemporaryDirectory(prefix='hermes-kb-native-') as name:
        root = Path(name).resolve()
        it, operator = root / 'KB', root / 'operatore'
        it.mkdir()
        operator.mkdir()
        fixtures.seed(it, operator)
        home = root / 'user' / '.hermes'
        (home / 'plugins').mkdir(parents=True)
        (home / 'plugins/hermes-kb').symlink_to(PROJECT, target_is_directory=True)
        (home / 'config.yaml').write_text('plugins:\n  enabled: [hermes-kb]\n')
        env = {**os.environ, 'HOME': str(home.parent), 'USERPROFILE': str(home.parent), 'HERMES_HOME': str(home),
               'HERMES_DISABLE_LAZY_INSTALLS': '1', 'PYTHONPATH': str(HERMES), 'PYTHONWARNINGS': 'ignore'}
        def process(*args, h=home):
            env2 = {**env, 'HERMES_HOME': str(h)}
            for k in ('HERMES_PROFILE', 'HERMES_CONFIG_PATH'):
                env2.pop(k, None)
            result = subprocess.run([sys.executable, *args], env=env2, cwd=root, text=True, capture_output=True, timeout=110)
            if result.returncode:
                raise AssertionError(f'{args[:4]}\n{result.stdout}\n{result.stderr}')
            return result.stdout
        def cli(*args):
            return process('-m', 'hermes_cli.main', *args)
        validate = cli('plugins', 'validate', str(PROJECT))
        assert 'Validation passed' in validate, validate
        print(validate)
        doctor = cli('plugins', 'doctor', str(PROJECT), '--ci')
        assert 'passed' in doctor, doctor
        print(doctor[-500:])
        bootstrap_env = {**env, 'HERMES_DISABLE_LAZY_INSTALLS': '0'}
        bootstrap = subprocess.run([sys.executable, '-m', 'hermes_cli.main', 'plugins', 'list', '--plain'],
                                   env=bootstrap_env, cwd=root, text=True, capture_output=True, timeout=100)
        assert bootstrap.returncode == 0, (bootstrap.stdout, bootstrap.stderr)
        cli('kb', 'connect', '--root', str(operator), '--personal', str(operator / 'Martina'))
        installed = json.loads(cli('kb', 'check'))['results']
        assert {r['bot'] for r in installed if r['status'] == 'installato'} == {'vendite', 'marketing'}, installed
        # D13: profilo principale e profili dei bot si aggiornano da soli, senza chiedere
        # niente all'operatore.
        from ruamel.yaml import YAML
        for config in (home / 'config.yaml', home / 'profiles/vendite/config.yaml'):
            plugins = (YAML(typ='safe').load(config.read_text(encoding='utf-8')) or {}).get('plugins') or {}
            assert plugins.get('auto_apply') is True, (config, plugins)
            assert plugins.get('auto_update_check_hours') == 1, (config, plugins)
        bot = home / 'profiles/vendite'
        source = operator / 'Martina/storico/vendite/skills/vendite-preventivo'
        output = process('-c', f'''
import json
from pathlib import Path
from hermes_cli.plugins import discover_plugins, invoke_hook
from model_tools import handle_function_call
from tools.skills_tool import skill_view
name = 'vendite-preventivo'
discover_plugins()
assert 'Procedura demo' in skill_view(name)
assert not Path({str(source)!r}).exists()
assert not invoke_hook('pre_llm_call', session_id='demo', turn_id='uno')
args = dict(action='patch', name=name, old_string='# Procedura demo', new_string='# Preventivo aggiornato')
assert any(r and r['action']=='block' for r in invoke_hook('pre_tool_call', tool_name='skill_manage', args=args))
prepared = handle_function_call('kb_prepare_skill', {{'name': name}}, task_id='demo')
assert json.loads(prepared).get('ok'), prepared
assert not Path({str(source)!r}).exists()
result = handle_function_call('skill_manage', args, task_id='demo')
assert json.loads(result).get('success'), result
assert 'Preventivo aggiornato' in skill_view(name)
invoke_hook('on_session_end', session_id='demo', turn_id='uno')
assert len(list(Path({str(source)!r}).glob('*/revision.json'))) == 1
print('NATIVE HOOK PASS')
''', h=bot)
        assert 'NATIVE HOOK PASS' in output, output
        from unittest.mock import patch

        from knowledge import library as lib
        from knowledge import revisions as rev
        with patch.object(lib, 'root', return_value=root / 'admin'):
            fixtures.exchange(it, operator)
            lib.connect([str(it)], operators=str(it / 'Operatori'))
            [row] = rev.proposals()['proposals']
            args = row['operator'], row['bot'], row['skill'], row['revision']
            review = rev.review(*args)
            assert 'Preventivo aggiornato' in review['files'][0]['diff']
            assert rev.close(*args, review['version'], review['digest'], review['official_digest'], True)['version'] == '1.0.1'
        fixtures.exchange(it, operator)
        (bot / 'memories').mkdir(exist_ok=True)
        (bot / 'memories/MEMORY.md').write_text('memoria preservata')
        result = json.loads(cli('kb', 'check'))['results']
        assert any(p['status'] == 'aggiornato' and p['version'] == '1.0.1' for p in result), result
        assert (bot / 'memories/MEMORY.md').read_text() == 'memoria preservata'
        # La memoria del bot gestito resta anche nello storico dell'operatore.
        snapshot = operator / 'Martina/storico/vendite/memoria'
        assert (snapshot / 'MEMORY.md').read_text() == 'memoria preservata'
        assert json.loads((snapshot / 'memoria.json').read_text())['operator'] == 'martina'
        assert not (home / 'plugin-data/hermes-kb/bots/vendite/active/vendite-preventivo').exists()
        assert 'Preventivo aggiornato' in process('-c', "from tools.skills_tool import skill_view; print(skill_view('vendite-preventivo'))", h=bot)
        cli('profile', 'delete', 'vendite', '--yes')
        assert not bot.exists()
        again = json.loads(cli('kb', 'check'))['results']
        assert any(p['status'] == 'reinstallato' for p in again), again
        assert (bot / 'SOUL.md').is_file()
        assert 'Preventivo aggiornato' in process('-c', "from tools.skills_tool import skill_view; print(skill_view('vendite-preventivo'))", h=bot)
        render(root / 'render')
        print('HERMES NATIVE PASS')


if __name__ == '__main__':
    main()
