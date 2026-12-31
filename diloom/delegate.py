#!/usr/bin/env python3
"""Delegated model work: diloom writes requests, the coding assistant answers.

No model connector is needed on a laptop: a step run with `--delegate` writes
its model requests as files and records them in `.diloom/pending.json`;
the assistant of the session (any tool reading the diloom skills) answers
each request in the file it names; the same step run with `--collect` reads
and validates the answers and carries on.

    diloom next [--json]     what is waiting: requests, answers, next command

Layout (under the spec root, git-ignored):

    .diloom/pending.json                 one entry per delegated step
    .diloom/requests/<step>/<id>.md      what to answer (self-contained)
    .diloom/answers/<step>/<id>.<ext>    where to write the answer
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

ROOT = '.diloom'


def base(project):
    path = os.path.join(project.spec_root, ROOT)
    marker = os.path.join(path, '.gitignore')
    if not os.path.exists(marker):
        os.makedirs(path, exist_ok=True)
        with open(marker, 'w', encoding='utf-8') as fh:
            fh.write('# diloom working files (requests and answers): never committed\n*\n')
    return path


def _load(project):
    path = os.path.join(base(project), 'pending.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    return {}


def _save(project, data):
    os.makedirs(base(project), exist_ok=True)
    with open(os.path.join(base(project), 'pending.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, indent=1)


def request_paths(project, step, rid, ext):
    req = os.path.join(base(project), 'requests', step, rid + '.md')
    ans = os.path.join(base(project), 'answers', step, rid + '.' + ext)
    return req, ans


def write_request(project, step, rid, text, ext, task):
    """Write one request with a header telling where and how to answer."""
    req, ans = request_paths(project, step, rid, ext)
    os.makedirs(os.path.dirname(req), exist_ok=True)
    os.makedirs(os.path.dirname(ans), exist_ok=True)
    header = ('<!-- diloom request · step %s · task %s -->\n'
              'Answer this request and write ONLY the answer (%s, no prose, no fences) to:\n'
              '`%s`\n\n---\n\n' % (step, task, 'YAML' if ext == 'yml' else 'JSON',
                                    os.path.relpath(ans, project.spec_root)))
    body = sl.redact(text)
    with open(req, 'w', encoding='utf-8') as fh:
        fh.write(header + body)
    _log(step, rid, task, 'request', len(header) + len(body))
    return {'id': rid, 'step': step, 'request': os.path.relpath(req, project.spec_root),
            'answer': os.path.relpath(ans, project.spec_root), 'task': task}


def register(project, step, items, collect, note=''):
    """Record a delegated step: its requests and the command that collects them."""
    data = _load(project)
    data[step] = {'collect': collect, 'note': note, 'items': items}
    _save(project, data)


def clear(project, step):
    data = _load(project)
    if step in data:
        del data[step]
        _save(project, data)


def answered(project, item):
    path = os.path.join(project.spec_root, item['answer'])
    return os.path.exists(path) and os.path.getsize(path) > 0


def read_answer(project, item):
    with open(os.path.join(project.spec_root, item['answer']), encoding='utf-8') as fh:
        text = fh.read()
    _log(item.get('step', ''), item['id'], item.get('task'), 'answer', len(text))
    return text


def _log(step, rid, task, side, chars):
    """Delegated work is paid by the assistant's subscription, out of sight:
    record its size in the usage log (about 4 characters a token) so that
    runs can be compared with provider calls."""
    tokens = chars // 4
    sl._log_usage({'provider': 'delegate', 'model': None}, '%s:%s' % (step, rid),
                  {'input_tokens' if side == 'request' else 'output_tokens': tokens}, None, None)


def status(project):
    out = []
    for step, entry in sorted(_load(project).items()):
        items = entry['items']
        done = [i for i in items if answered(project, i)]
        out.append({'step': step, 'total': len(items), 'answered': len(done),
                    'pending': [i for i in items if not answered(project, i)],
                    'collect': entry['collect'], 'note': entry.get('note', '')})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('next',))
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    steps = status(project)
    if args.json:
        print(json.dumps(steps, indent=1))
        return 0
    if not steps:
        print('nothing delegated is waiting')
        return 0
    for s in steps:
        print('%s: %d/%d answered%s' % (s['step'], s['answered'], s['total'],
                                        ' — ' + s['note'] if s['note'] else ''))
        for item in s['pending'][:50]:
            print('  answer %s  ->  %s  (task %s)' % (item['request'], item['answer'], item['task']))
        if len(s['pending']) > 50:
            print('  … %d more' % (len(s['pending']) - 50))
        print('  then: %s' % s['collect'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
