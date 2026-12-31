#!/usr/bin/env python3
"""Measure `diloom diff` on a clone of a real Python project (FastAPI, Flask, Django).

    tools/bench_diff.py CLONE [--plant 40] [--seed 1]

Silence: every Python file is written again from its syntax tree (comments, quotes, line
breaks and spacing all change, behaviour does not); anything reported is a false alarm.
Detection: the guard of N random sites is removed (a `Depends(...)` parameter or an
annotated alias of a route handler, a `permission_classes` of a Django view); a site is
found when a route of its file lost or changed that guard. The clone itself is not modified.
"""
import argparse
import ast
import json
import os
import random
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import behaviour as bh  # noqa: E402


def python_files(top):
    for path in bh.files_at(top, 'HEAD'):
        if path.endswith('.py') and '/migrations/' not in path:
            full = os.path.join(top, path)
            with open(full, encoding='utf-8', errors='replace') as fh:
                text = fh.read()
            try:
                yield path, full, text, ast.parse(text)
            except (SyntaxError, ValueError):
                continue


def reset(top):
    subprocess.run(['git', '-C', top, 'checkout', '-q', '-f', '.'], check=True)


def silence(top):
    lines = files = 0
    for _path, full, text, tree in python_files(top):
        new = ast.unparse(tree) + '\n'
        if new != text:
            files += 1
            lines += len(text.splitlines())
            with open(full, 'w', encoding='utf-8') as fh:
                fh.write(new)
    result = bh.compare(top, 'HEAD')
    reset(top)
    return {'files': files, 'lines_in_them': lines, 'routes': result['routes_read'], 'false_alarms': bh.total(result)}


def sites(top):
    """[(path, handler or view, the edit)]: places where one guard can be taken away."""
    out = []
    for path, _full, _text, tree in python_files(top):
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                    isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in bh.PythonWeb.VERBS
                    for d in n.decorator_list):
                args = n.args.args
                first = len(args) - len(n.args.defaults)
                for i, a in enumerate(args):
                    default = n.args.defaults[i - first] if i >= first else None
                    if default is not None and bh.guards_of(bh._depends(default, {})):
                        out.append((path, n.name, ('default', n.lineno, a.arg)))
            elif isinstance(n, ast.ClassDef):
                for stmt in n.body:
                    if isinstance(stmt, ast.Assign) and getattr(stmt.targets[0], 'id', '') == 'permission_classes' \
                            and 'AllowAny' not in ast.dump(stmt.value) and getattr(stmt.value, 'elts', None):
                        out.append((path, n.name, ('class', n.lineno, '')))
    return out


def plant(top, chosen):
    for path in {p for p, _n, _e in chosen}:
        full = os.path.join(top, path)
        with open(full, encoding='utf-8') as fh:
            tree = ast.parse(fh.read())
        for _p, name, (kind, line, arg) in [c for c in chosen if c[0] == path]:
            node = next(n for n in ast.walk(tree) if getattr(n, 'name', None) == name and n.lineno == line)
            if kind == 'class':
                for stmt in node.body:
                    if isinstance(stmt, ast.Assign) and getattr(stmt.targets[0], 'id', '') == 'permission_classes':
                        stmt.value = ast.parse('[AllowAny]', mode='eval').body
            else:
                args = node.args.args
                i = next(i for i, a in enumerate(args) if a.arg == arg)
                node.args.defaults[i - (len(args) - len(node.args.defaults))] = ast.Constant(None)
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(ast.unparse(tree) + '\n')


def detection(top, count, seed):
    routed = {(r['file'], r['handler'].split('.')[0]) for r in head_routes(top)}
    found = sorted({s for s in sites(top) if (s[0], s[1]) in routed})
    chosen = random.Random(seed).sample(found, min(count, len(found)))
    plant(top, chosen)
    result = bh.compare(top, 'HEAD')
    after = {(r['file'], r['handler'].split('.')[0]) for r in head_routes(top, result, chosen)}
    reset(top)
    missed = ['%s::%s' % (p, n) for p, n, _e in chosen if (p, n) not in after]
    return {'sites': len(found), 'planted': len(chosen), 'found': len(chosen) - len(missed), 'missed': missed,
            'reported_routes': sum(len(result['routes'][k]) for k in ('opened', 'unsure', 'changed'))}


def head_routes(top, result=None, chosen=()):
    """Routes of the working copy, or those a comparison reports, with their handler."""
    with tempfile.TemporaryDirectory() as tmp:
        bh.copy_tree(top, tmp)
        rows = list(bh.routes(tmp, bh.applications(tmp)).values())
    if result is None:
        return rows
    said = {(r['verb'], r['path'], r['file']) for k in ('opened', 'unsure', 'changed') for r in result['routes'][k]}
    return [r for r in rows if (r['verb'], r['path'], r['file']) in said]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('clone')
    parser.add_argument('--plant', type=int, default=40)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()
    start = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        top = os.path.join(tmp, 'clone')
        subprocess.run(['git', 'clone', '-q', '--shared', os.path.abspath(args.clone), top], check=True)
        out = {'project': os.path.basename(os.path.abspath(args.clone)),
               'commit': bh.git(top, 'rev-parse', '--short', 'HEAD').decode().strip(),
               'silence': silence(top), 'detection': detection(top, args.plant, args.seed)}
    out['seconds'] = round(time.time() - start)
    print(json.dumps(out))


if __name__ == '__main__':
    main()
