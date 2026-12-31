"""Vue single-file components (.vue), read with the TypeScript/JavaScript adapter.

The `<script>` / `<script setup>` block is parsed by ts_next with the other lines
blanked, so line numbers stay those of the file. Its top-level functions,
computed values and watchers become `<Component>.<name>` symbols.

The `<template>` block becomes one `component` symbol (its lines only, so the
script's functions are not nested in it) holding what a user can do there:

    actions             functions an event runs (`@click="save"`, `@submit.prevent="run()"`,
                        `@saved="(id) => show({ id })"`): those functions become `ui_action`
                        entry points, as Livewire `wire:click` actions do
    guarded_actions     action -> the `v-if` / `v-show` conditions of the elements around it
                        (what the screen checks before offering the action)
    calls               actions and child components used (`<FicheDialog ...>`)
"""
import os
import re
from html.parser import HTMLParser

from spec_lib import Symbol

BLOCK_RE = re.compile(r'<(script|template)\b([^>]*)>(.*)</\1>', re.S | re.I)
EVENT_RE = re.compile(r'^(?:@|v-on:)([\w:.-]+)$')
COND_ATTRS = ('v-if', 'v-else-if', 'v-show')
JS_WORDS = {'if', 'for', 'while', 'return', 'function', 'await', 'async', 'new', 'typeof', 'true', 'false',
            'null', 'undefined', 'this', 'let', 'const', 'var'}


def _blocks(source):
    """{'script': (first line, text), 'template': (first line, text)}: the outer blocks."""
    out = {}
    pos = 0
    while True:
        m = re.search(r'<(script|template)\b[^>]*>', source[pos:], re.I)
        if not m:
            break
        tag = m.group(1).lower()
        start = pos + m.end()
        if tag == 'template':          # templates nest: find the matching close tag
            depth, i = 1, start
            for t in re.finditer(r'<(/?)template\b[^>]*?(/?)>', source[start:], re.I):
                if t.group(2):
                    continue
                depth += -1 if t.group(1) else 1
                if depth == 0:
                    i = start + t.start()
                    break
            end = i
        else:
            close = source.find('</script>', start)
            end = close if close >= 0 else len(source)
        if tag not in out:
            out[tag] = (source[:start].count('\n') + 1, source[start:end])
        pos = end + 1
    return out


def _called_names(expr):
    """Functions an event expression runs: `save`, `run()`, `(id) => show({ id })`."""
    expr = expr.strip()
    if re.fullmatch(r'[A-Za-z_$][\w$]*', expr):
        return [expr]
    names = re.findall(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*\(', expr)
    return [n for n in names if n not in JS_WORDS and n != '$emit']


class _Template(HTMLParser):

    def __init__(self, first_line):
        super().__init__(convert_charrefs=True)
        self.first_line = first_line
        self.stack = []                 # (tag, condition or None)
        self.actions = {}               # name -> set of conditions around it
        self.components = []
        self.conditions = []

    def _open(self, tag, attrs, closing):
        cond = next((v for k, v in attrs if k in COND_ATTRS and v), None)
        if cond:
            self.conditions.append(cond.strip())
        around = [c for _t, c in self.stack if c] + ([cond] if cond else [])
        for k, v in attrs:
            m = EVENT_RE.match(k or '')
            if m and v:
                for name in _called_names(v):
                    self.actions.setdefault(name, set()).update(c.strip() for c in around)
        raw = self.get_starttag_text() or ''
        name = re.match(r'<\s*([\w.-]+)', raw)
        if name and name.group(1)[:1].isupper() and name.group(1) not in self.components:
            self.components.append(name.group(1))
        if not closing:
            self.stack.append((tag, cond))

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, tag in ('br', 'hr', 'img', 'input', 'meta', 'link', 'col', 'area', 'source'))

    def handle_startendtag(self, tag, attrs):
        self._open(tag, attrs, True)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def parse_vue(path, source, is_test=False):
    import ts_next
    comp = os.path.splitext(os.path.basename(path))[0]
    blocks = _blocks(source)
    out = []
    lines = source.split('\n')
    if 'script' in blocks:
        first, text = blocks['script']
        # blank every other line: positions stay those of the .vue file
        masked = '\n'.join([''] * (first - 1)) + text
        lang_ts = bool(re.search(r'<script\b[^>]*lang=["\']ts', source))
        for s in ts_next.parse_ts(path[:-4] + ('.ts' if lang_ts else '.js'), masked, is_test=is_test):
            name = s.name if s.name.startswith(comp + '.') else '%s.%s' % (comp, s.name)
            out.append(Symbol('%s::%s' % (path, name), path, name, s.kind, s.start, s.end, s.info, s.norm))
    if 'template' in blocks:
        first, text = blocks['template']
        parser = _Template(first)
        try:
            parser.feed(text)
            parser.close()
        except Exception:               # a template HTMLParser cannot follow: actions unknown
            pass
        own = {s.name.split('.', 1)[1]: s for s in out}
        actions = sorted(a for a in parser.actions if a in own)
        for a in actions:
            if own[a].kind in ('function', 'component'):
                own[a].kind = 'ui_action'
        last = first + text.count('\n')
        body = '\n'.join(lines[first - 1:last])
        out.append(Symbol('%s::%s' % (path, comp), path, comp, 'component', first, last,
                          {'actions': actions, 'components': parser.components,
                           'calls': actions + parser.components,
                           'guarded_actions': {a: sorted(c) for a, c in parser.actions.items()
                                               if a in own and c},
                           'conditions': list(dict.fromkeys(parser.conditions))[:60]},
                          ' '.join(body.split())))
    return out
