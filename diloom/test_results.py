#!/usr/bin/env python3
"""Test results as evidence, read from the files a test run leaves behind.

Two formats, told apart by their content:

- JUnit XML, which most runners write (pytest --junitxml, PHPUnit --log-junit,
  Vitest/Jest junit reporters, ...);
- a plain log, read with the `test_log` patterns of the framework pack (Odoo
  writes no JUnit: its runner logs `Starting Class.test ...` and
  `FAIL: Class.test` lines).

Each result is matched to a test symbol of the graph (`path::Class.method`)
by its class and method names, the file path telling homonyms apart. The
outcome of a test is `passed`, `failed` or `skipped`; a failure wins over
anything else reported for the same test (subtests), then a skip.
"""
import glob
import os
import re
import xml.etree.ElementTree as ET

# A log announces every test as started, then reports its skip or failure.
RANK = {'passed': 0, 'skipped': 1, 'failed': 2}


def _expand(paths):
    out = []
    for p in paths or []:
        for part in str(p).split(os.pathsep):
            if part:
                out += sorted(glob.glob(part, recursive=True)) or ([part] if os.path.exists(part) else [])
    return out


def _junit(text):
    root = ET.fromstring(text)
    for case in root.iter('testcase'):
        name = re.sub(r'\s+with data set .*$|\[.*\]$|\(.*\)$', '', case.get('name') or '').strip()
        classname = case.get('classname') or case.get('class') or ''
        cls = re.split(r'[.\\/]', classname)[-1] if classname else ''
        if case.get('file'):
            hint = case.get('file').replace('\\', '/')
        else:                           # dotted module path, the class last
            hint = '/'.join(re.split(r'[.\\]', classname)[:-1])
        if case.find('failure') is not None or case.find('error') is not None:
            outcome = 'failed'
        elif case.find('skipped') is not None:
            outcome = 'skipped'
        else:
            outcome = 'passed'
        yield hint, cls, name, outcome


def _log(text, spec):
    prefix = spec.get('module_prefix', '')

    def hint(module):
        module = module[len(prefix):] if prefix and module.startswith(prefix) else module
        return module.replace('.', '/')
    for kind, outcome in (('start', 'passed'), ('skip', 'skipped'), ('fail', 'failed')):
        pattern = spec.get(kind)
        if not pattern:
            continue
        for m in re.finditer(pattern, text, re.M):
            cls, _, meth = m.group('test').rpartition('.')
            yield hint(m.groupdict().get('module') or ''), cls.split('.')[-1], meth, outcome
    if spec.get('class_fail'):
        for m in re.finditer(spec['class_fail'], text, re.M):
            yield hint(m.group('module')), m.group('cls'), '*', 'failed'


def read(paths, pack=None):
    """[(path hint, class, method, outcome)] from every results file given
    (paths or globs, several joined by os.pathsep)."""
    spec = (pack or {}).get('test_log') or {}
    out = []
    for path in _expand(paths):
        with open(path, encoding='utf-8', errors='replace') as fh:
            text = fh.read()
        if re.search(r'<testsuites?\b', text[:2000]):
            out += list(_junit(text))
        elif spec:
            out += list(_log(text, spec))
    return out


def match(results, test_keys):
    """{graph test key: outcome} for the results that name a known test."""
    by_name = {}
    for key in test_keys:
        path, _, name = key.partition('::')
        cls, _, meth = name.rpartition('.')
        by_name.setdefault((cls.split('.')[-1], meth), []).append((path, key))
    out = {}
    for hint, cls, meth, outcome in results:
        if meth == '*':                 # the whole class
            cands = [c for (k_cls, _m), cs in by_name.items() if k_cls == cls for c in cs]
        else:
            cands = by_name.get((cls, meth)) or []
        if hint:                        # the file must agree, even for a single candidate
            stem = re.sub(r'\.\w+$', '', hint).strip('/')
            cands = [c for c in cands if stem.endswith(re.sub(r'\.\w+$', '', c[0]))
                     or re.sub(r'\.\w+$', '', c[0]).endswith(stem)]
        if meth != '*' and len(cands) != 1:
            continue                    # unknown or still ambiguous: no evidence
        for _path, key in cands:
            if RANK[outcome] >= RANK.get(out.get(key), -1):
                out[key] = outcome
    return out
