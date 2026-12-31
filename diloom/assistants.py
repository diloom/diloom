#!/usr/bin/env python3
"""diloom skills for coding assistants: install, update, list.

    diloom tools                     list the supported assistants
    diloom update                    refresh the installed skills (after upgrading diloom)
    (installation: `diloom init --tools claude,codex` or `--tools detect|all|none`)

Skills are written once to `.agents/skills/diloom*/SKILL.md` under the spec
root (where the assistant works); tools that do not read `.agents/skills/` get
a link from their own folder. The configured tools are recorded in
`.agents/skills/.diloom-target`. Every `diloom*` skill folder is managed:
`update` replaces it whole, so put local guidance in another skill.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.join(HERE, 'templates', 'skills')
TARGET = '.diloom-target'
LEGACY_MARK = '# diloom in Claude Code'


def registry():
    with open(os.path.join(HERE, 'assistants.yml'), encoding='utf-8') as fh:
        return sl.load_yaml(fh.read())


def detect(root):
    found = []
    for tool in registry()['tools']:
        if any(os.path.exists(os.path.join(root, p)) for p in tool.get('detect', [])):
            found.append(tool['id'])
    return found


def resolve(root, spec):
    ids = [t['id'] for t in registry()['tools']]
    if spec in (None, '', 'detect'):
        chosen = detect(root) or ['agents']
    elif spec == 'all':
        chosen = ids
    elif spec == 'none':
        chosen = []
    else:
        chosen = [s.strip() for s in spec.split(',') if s.strip()]
        unknown = [c for c in chosen if c not in ids]
        if unknown:
            raise SystemExit('unknown tool(s): %s (known: %s)' % (', '.join(unknown), ', '.join(ids)))
    return chosen


def install(root, tools):
    """Write the skills to the shared folder and link them for each tool."""
    reg = registry()
    shared = os.path.join(root, reg['shared_dir'])
    names = sorted(os.listdir(SKILLS))
    written = []
    if not tools:
        return written
    for name in names:
        dest = os.path.join(shared, name)
        if os.path.isdir(dest) and not os.path.islink(dest):
            shutil.rmtree(dest)
        shutil.copytree(os.path.join(SKILLS, name), dest)
        written.append(os.path.relpath(dest, root))
    for tool in reg['tools']:
        if tool['id'] not in tools or not tool.get('link_dir'):
            continue
        link_root = os.path.join(root, tool['link_dir'])
        os.makedirs(link_root, exist_ok=True)
        for name in names:
            link = os.path.join(link_root, name)
            if os.path.islink(link):
                os.remove(link)
            elif os.path.isdir(link):
                legacy = os.path.join(link, 'SKILL.md')
                text = open(legacy, encoding='utf-8').read() if os.path.exists(legacy) else ''
                if LEGACY_MARK not in text and name != 'diloom':
                    print('  kept %s (not managed by diloom)' % os.path.relpath(link, root))
                    continue
                shutil.rmtree(link)          # older single-file diloom skill
            target = os.path.relpath(os.path.join(shared, name), link_root)
            if os.name == 'nt':
                shutil.copytree(os.path.join(shared, name), link)
            else:
                os.symlink(target, link)
            written.append('%s -> %s' % (os.path.relpath(link, root), target))
    os.makedirs(shared, exist_ok=True)
    with open(os.path.join(shared, TARGET), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(tools) + '\n')
    return written


def configured(root):
    path = os.path.join(root, registry()['shared_dir'], TARGET)
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return [l.strip() for l in fh if l.strip()]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', choices=('tools', 'update'))
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    root = project.spec_root
    if args.command == 'tools':
        here = set(configured(root))
        found = set(detect(root))
        for t in registry()['tools']:
            print('%-15s %-38s %-12s %s%s' % (
                t['id'], t['name'], t['invoke'].format(skill='diloom') if '{skill}' in t['invoke'] else t['invoke'],
                'verified' if t.get('verified') else 'not run yet',
                ' · configured' if t['id'] in here else ' · detected' if t['id'] in found else ''))
        return 0
    tools = configured(root)
    if not tools:
        print('no diloom skills installed here: run `diloom init --tools <ids>`')
        return 1
    for line in install(root, tools):
        print('  refreshed ' + line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
