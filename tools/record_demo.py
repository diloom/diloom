"""Records the demo of the README: real commands, run in a real terminal, with their real output and timing.

    python tools/record_demo.py SHOP OUT.cast
    agg --theme github-dark --font-size 18 --last-frame-duration 5 OUT.cast assets/demo/demo.gif

SHOP: the shop of docs/getting-started.md, its specs committed. Only the typing is simulated.
agg: https://github.com/asciinema/agg
"""
import fcntl
import json
import os
import pty
import struct
import subprocess
import sys
import termios
import time

COLS, ROWS = 92, 31
CHECK = '''    if order["status"] == "shipped":
        raise HTTPException(409, "A shipped order cannot be cancelled")
'''
GREY, GREEN, OFF = '\x1b[38;5;245m', '\x1b[1;32m', '\x1b[0m'


class Recorder:
    def __init__(self, cwd):
        self.cwd, self.now, self.events = cwd, 0.0, []

    def out(self, text, wait=0.0):
        self.events.append([round(self.now, 3), 'o', text])
        self.now += wait

    def type(self, text, wait):
        for char in text:
            self.out(char, 0.022)
        self.now += wait

    def say(self, text):
        self.out(GREY)
        self.type('# ' + text, 0.3)
        self.out(OFF + '\r\n')

    def run(self, command, wait, code=0):
        self.out(GREEN + '$ ' + OFF)
        self.type(command, 0.3)
        self.out('\r\n')
        main, child = pty.openpty()
        fcntl.ioctl(child, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, COLS, 0, 0))
        env = dict(os.environ, TERM='xterm-256color', GIT_PAGER='cat')
        started, begin = time.monotonic(), self.now
        process = subprocess.Popen(['/bin/sh', '-c', command], cwd=self.cwd, env=env,
                                   stdin=subprocess.DEVNULL, stdout=child, stderr=child)
        os.close(child)
        while True:
            try:
                data = os.read(main, 65536)
            except OSError:  # Linux: the terminal is closed
                break
            if not data:
                break
            self.now = begin + time.monotonic() - started
            self.out(data.decode('utf-8', 'replace'))
        os.close(main)
        if process.wait() != code:
            sys.exit('failed: ' + command)
        self.now += wait


def main():
    shop, target = sys.argv[1:]
    subprocess.run(['git', 'reset', '-q', '--hard'], cwd=shop, check=True)
    r = Recorder(shop)
    r.say('A rule nobody had written down. diloom wrote it from the code:')
    r.run("grep -A 5 'A shipped order' openspec/specs/main/main/spec.md", 3.2)
    r.out('\x1b[2J\x1b[H')
    path = os.path.join(shop, 'main.py')
    with open(path) as f:
        source = f.read()
    if CHECK not in source:
        sys.exit('main.py: the check on shipped orders is not there')
    with open(path, 'w') as f:
        f.write(source.replace(CHECK, ''))
    subprocess.run(['git', 'add', 'main.py'], cwd=shop, check=True)
    r.say('Weeks later, a "simplification" removes the check:')
    r.run('git diff --staged -U1 --color', 2.8)
    r.out('\r\n')
    r.say('Before the commit:')
    r.run("diloom drift --staged", 0.5, code=1)
    r.out('')
    with open(target, 'w') as f:
        f.write(json.dumps({'version': 2, 'width': COLS, 'height': ROWS}) + '\n')
        f.writelines(json.dumps(e, ensure_ascii=False) + '\n' for e in r.events)


if __name__ == '__main__':
    main()
