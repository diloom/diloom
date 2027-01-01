"""The diloom command installed from the extension for real, with the tool named and from PyPI (vscode.extension.020).

    python tests/try_install.py uv|pipx|python

Not a test of the suite, which calls no network: .github/workflows/install.yml plays it on Linux, macOS and
Windows. The extension runs under node with the fake of VS Code; the home is a new one, and the PATH holds
the tool asked for, git and nothing else. Installed, the command reads a route that lost its guard."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

import vscode_ts

WINDOWS = os.name == 'nt'
APP = '''from fastapi import Depends, FastAPI

app = FastAPI()


def admin(): ...


@app.post("/refund")
def refund(user=Depends(admin)):
    return {}
'''
PLAY = '''
const vscode = await import('vscode');
ext.SHARED.length = 0;
const context = { subscriptions: [], globalStorageUri: vscode.Uri.file(%(storage)s), extension: { id: 'diloom.diloom', packageJSON: {} },
  workspaceState: { get() {}, update: async () => {} } };
await ext.activate(context);
const row = async () => (await vscodeLog.views['diloom.changes'].provider.getChildren())[0];
const read = i => i?.text ?? i?.section?.title ?? null;
const before = await row();
await vscode.commands.executeCommand('diloom.install');
const after = await row();
process.stdout.write(JSON.stringify({ before: read(before), after: read(after), messages: vscodeLog.messages,
  question: vscodeLog.dialogs[0], path: vscodeState.config?.['diloom.path'] ?? null, output: vscodeLog.output.join('') }), () => process.exit(0));
'''


def changed(code):
    """A repository where a route just lost its guard."""
    file = os.path.join(code, 'main.py')
    with open(file, 'w', encoding='utf-8') as fh:
        fh.write(APP)
    with open(os.path.join(code, 'requirements.txt'), 'w', encoding='utf-8') as fh:
        fh.write('fastapi\n')
    for args in (['init', '-q', '-b', 'main'], ['add', '-A'], ['-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm', 'start']):
        subprocess.run(['git', *args], cwd=code, check=True)
    with open(file, 'w', encoding='utf-8') as fh:
        fh.write(APP.replace('user=Depends(admin)', ''))


def git(folder):
    """A folder for the PATH where git is, and none of the tools."""
    file = shutil.which('git')
    if WINDOWS:
        return os.path.dirname(file)
    os.symlink(file, os.path.join(folder, 'git'))
    return folder


def only(tool, folder):
    """A folder for the PATH where `tool` is found, and neither of the others."""
    if tool == 'python':
        return os.path.dirname(os.path.realpath(sys.executable))
    file = shutil.which(tool)
    if not file:
        sys.exit('%s is not on this machine' % tool)
    if WINDOWS:             # a link needs a right there: the program is copied, uv and pipx are one file
        shutil.copy(file, folder)
    else:
        os.symlink(os.path.realpath(file) if tool == 'uv' else file, os.path.join(folder, tool))
    return folder


def main(tool):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = os.path.realpath(tmp)
        home, folder, code = (os.path.join(tmp, n) for n in ('a home', 'bin', 'code'))
        for d in (home, folder, code):
            os.makedirs(d)
        changed(code)
        # the folders this machine sets for its own tools would hide where they go for a user
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('UV_', 'PIPX_', 'XDG_', 'PIP_', 'CONDA_', 'VIRTUAL_ENV'))}
        system = os.path.join(env.get('SystemRoot', r'C:\Windows'), 'System32') if WINDOWS else '/bin'
        env.update(HOME=home, USERPROFILE=home, PATH=os.pathsep.join([only(tool, folder), git(folder), system]))
        if tool == 'uv' and sys.platform == 'darwin':
            env['PATH'] += ':/usr/bin'          # the Python of Apple, too old: uv finds it first on a Mac
        if WINDOWS:
            env.update(LOCALAPPDATA=os.path.join(home, 'AppData', 'Local'), APPDATA=os.path.join(home, 'AppData', 'Roaming'))
        os.environ.clear()
        os.environ.update(env)
        got = vscode_ts.run(PLAY % {'storage': json.dumps(os.path.join(home, 'storage'))},
                            state={'folders': [code], 'answers': ['Install']}, imports=[('ext', 'extension')], cwd=home)
        print(got.pop('output'))
        print(json.dumps(got, indent=1, ensure_ascii=False))
        name = {'python': 'With the Python of this computer', 'uv': 'With uv', 'pipx': 'With pipx'}[tool]
        assert got['before'] == 'Install the diloom command', 'a diloom was there before'
        assert name in got['question'][3], 'another tool was taken'
        assert got['messages'][-1] == 'diloom: its command is installed: the views now read your code.', 'not installed'
        assert got['after'] == 'Lost every guard', 'installed, and the view does not read the code'
        exe = 'diloom.exe' if WINDOWS else 'diloom'
        places = [got['path']] if got['path'] else [os.path.join(home, '.local', 'bin', exe),
                                                    os.path.join(home, 'storage', 'command', 'Scripts' if WINDOWS else 'bin', exe)]
        [file] = [p for p in places if os.path.isfile(p)]
        print(file)
        print(subprocess.run([file, '--version'], check=True, capture_output=True, text=True).stdout)
        subprocess.run([file, 'lsp', '--check'], check=True)


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('uv', 'pipx', 'python'):
        sys.exit(__doc__)
    main(sys.argv[1])
