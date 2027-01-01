"""Run the extension's TypeScript under node, VS Code replaced by tests/vscode_fake/vscode.mjs,
each .ts compiled by the extension's TypeScript (editors/vscode/node_modules: npm install there)."""
import json
import os
import pathlib
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'editors', 'vscode', 'src')
NODE = shutil.which('node')
TYPESCRIPT = os.path.join(HERE, '..', 'editors', 'vscode', 'node_modules', 'typescript')
READY = bool(NODE) and os.path.isdir(TYPESCRIPT)


def module(name):
    return json.dumps(pathlib.Path(os.path.abspath(os.path.join(SRC, name + '.ts'))).as_uri())


def run(body, state=None, imports=(), env=None, cwd=None):
    """The JSON a script prints: `imports` are (alias, module name) of src/, `state` the
    fake's settings, folders and answers (see vscode.mjs); `body` may await and must end by
    calling out(value); `env` replaces variables of the environment (HOME, PATH), `cwd` is node's folder."""
    lines = ['globalThis.vscodeState = %s;' % json.dumps(state or {}),
             'const out = v => process.stdout.write(JSON.stringify(v));']
    lines += ['const %s = await import(%s);' % (alias, module(name)) for alias, name in imports]
    script = '\n'.join(lines) + '\n' + body
    res = subprocess.run([NODE, '--no-warnings',
                          '--import', pathlib.Path(HERE, 'vscode_fake', 'register.mjs').as_uri(),
                          '--input-type=module', '-e', script], capture_output=True, text=True, encoding='utf-8',
                         env=dict(os.environ, **(env or {})), cwd=cwd)
    if res.returncode:
        raise AssertionError('node failed:\n%s' % res.stderr[-3000:])
    return json.loads(res.stdout)
