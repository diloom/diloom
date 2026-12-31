#!/usr/bin/env python3
"""diloom doctor: whether a project is ready, and what to do when it is not.

    diloom doctor [--repo CODE] [--spec-root SPECS] [--json]

Checks, changing nothing: Python and the packages diloom reads with, the
openspec/ folder and its config.yaml, the packages the profile needs, the
skills installed for the coding assistants (and whether `diloom update` would
change them), the MCP server declared for an agent, the model diloom would call
(none is fine: everything runs but verdicts and generated prose), the graph,
built in memory, and the proofs it records that no longer hold (stale, failed, or
a journey played on other code). Each check is ok, warn, fail or info, with what to do; the exit
code is 1 when one fails.
"""
import argparse
import filecmp
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

STATES = ('ok', 'info', 'warn', 'fail')
MIN_PYTHON = (3, 10)
# the packages a profile reads its code with (pyproject's extras)
PROFILE_PACKAGES = {
    'laravel': (['tree_sitter', 'tree_sitter_php'], 'laravel'),
    'nextjs': (['tree_sitter', 'tree_sitter_typescript'], 'nextjs'),
    'fastapi': (['tree_sitter', 'tree_sitter_typescript'], 'fastapi'),
    'django': (['tree_sitter', 'tree_sitter_typescript'], 'django'),
}


def check(name, state, message, fix=None):
    return {'check': name, 'state': state, 'message': message, 'fix': fix}


def has_module(name):
    return importlib.util.find_spec(name) is not None


def check_python(version=None):
    version = version or sys.version_info[:3]
    shown = '.'.join(str(n) for n in version)
    if tuple(version[:2]) < MIN_PYTHON:
        return check('python', 'fail', 'Python %s: diloom needs %d.%d or later' % ((shown,) + MIN_PYTHON),
                     'install a newer Python, then diloom again')
    if not has_module('yaml'):
        return check('python', 'fail', 'Python %s, PyYAML missing: the specs cannot be read' % shown,
                     'pip install pyyaml')
    return check('python', 'ok', 'Python %s, PyYAML' % shown)


def check_specs(project):
    folder = project.openspec()
    if not os.path.isdir(folder):
        return check('specs', 'fail', 'no openspec/ folder in %s' % project.spec_root,
                     'diloom init --repo %s' % project.code_root)
    if not os.path.exists(project.config_path):
        return check('specs', 'warn', 'openspec/ without config.yaml: read as an Odoo project',
                     'diloom init writes it; set `profile:` if this is not Odoo')
    try:
        with open(project.config_path, encoding='utf-8') as fh:
            conf = sl.load_yaml(fh.read()) or {}
    except Exception as exc:        # a YAML error of any kind: say it, do not crash
        return check('specs', 'fail', '%s does not parse: %s' % (os.path.relpath(project.config_path, project.spec_root),
                                                                  str(exc).split('\n')[0]),
                     'fix the YAML of config.yaml')
    if 'profile' not in conf and not project.all_units():
        return check('specs', 'fail', 'config.yaml says nothing to diloom: no `profile:`, and no Odoo addon here',
                     'diloom init --repo %s adds its keys and keeps the others' % project.code_root)
    try:
        with open(project.openspec('.gitignore'), encoding='utf-8') as fh:
            hidden = any(line.strip() in ('/changes/', 'changes/', '/changes', 'changes') for line in fh)
    except OSError:
        hidden = False
    if hidden:
        return check('specs', 'warn', 'openspec/.gitignore hides openspec/changes/: the changes written with OpenSpec '
                     'are not in git', 'take the line /changes/ out of openspec/.gitignore')
    units = conf.get('units') or {}
    return check('specs', 'ok', 'profile %s, %d units declared' % (project.profile, len(units))
                 if units else 'profile %s' % project.profile)


def check_profile(project):
    need = PROFILE_PACKAGES.get(project.profile)
    if not need:
        return check('profile', 'ok', 'profile %s: nothing more to install' % project.profile)
    missing = [m for m in need[0] if not has_module(m)]
    if missing:
        return check('profile', 'fail', 'profile %s: %s missing' % (project.profile, ', '.join(missing)),
                     'pip install "diloom[%s]"' % need[1])
    return check('profile', 'ok', 'profile %s: %s installed' % (project.profile, ', '.join(need[0])))


def _same_tree(a, b):
    cmp = filecmp.dircmp(a, b)
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _match, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    return not mismatch and not errors and all(_same_tree(os.path.join(a, d), os.path.join(b, d))
                                               for d in cmp.common_dirs)


def check_skills(project):
    import assistants
    root = project.spec_root
    tools = assistants.configured(root)
    if not tools:
        return check('skills', 'info', 'no diloom skills installed for a coding assistant',
                     'diloom init --repo %s --tools detect' % project.code_root)
    reg = assistants.registry()
    shared = os.path.join(root, reg['shared_dir'])
    names = sorted(os.listdir(assistants.SKILLS))
    stale = [n for n in names if not os.path.isdir(os.path.join(shared, n))
             or not _same_tree(os.path.join(assistants.SKILLS, n), os.path.join(shared, n))]
    unlinked = [t['id'] for t in reg['tools'] if t['id'] in tools and t.get('link_dir')
                and not all(os.path.exists(os.path.join(root, t['link_dir'], n)) for n in names)]
    problems = []
    if stale:
        problems.append('%s not as this diloom writes %s' % (', '.join(stale), 'it' if len(stale) == 1 else 'them'))
    if unlinked:
        problems.append('not linked for %s' % ', '.join(unlinked))
    if problems:
        return check('skills', 'warn', 'skills for %s: %s' % (', '.join(tools), '; '.join(problems)), 'diloom update')
    return check('skills', 'ok', 'skills up to date for %s' % ', '.join(tools))


def _declares(server):
    """Whether an MCP server entry runs `diloom mcp`."""
    if not isinstance(server, dict):
        return False
    words = [str(server.get('command') or '')] + [str(a) for a in server.get('args') or []]
    text = ' '.join(words)
    if 'mcp_server' in text:
        return True
    return 'diloom' in text and re.search(r'(^|\s|/)mcp(\s|$)', text) is not None


def mcp_declarations(project, home=None):
    """Where an agent is told to start `diloom mcp`: [where]."""
    home = home or os.path.expanduser('~')
    found = []
    for root in sorted({project.spec_root, project.code_root}):
        path = os.path.join(root, '.mcp.json')
        try:
            with open(path, encoding='utf-8') as fh:
                servers = (json.load(fh) or {}).get('mcpServers') or {}
        except (OSError, ValueError, AttributeError):
            continue
        if any(_declares(s) for s in servers.values()):
            found.append(os.path.relpath(path, project.spec_root))
    try:
        with open(os.path.join(home, '.claude.json'), encoding='utf-8') as fh:
            conf = json.load(fh) or {}
        servers = dict(conf.get('mcpServers') or {})
        for root in (project.spec_root, project.code_root):
            servers.update(((conf.get('projects') or {}).get(root) or {}).get('mcpServers') or {})
        if any(_declares(s) for s in servers.values()):
            found.append('Claude Code settings (~/.claude.json)')
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(os.path.join(home, '.codex', 'config.toml'), encoding='utf-8') as fh:
            text = fh.read()
        # one [mcp_servers.<name>] table per server; its body starts diloom mcp
        for section in re.split(r'^\s*\[', text, flags=re.M):
            name, _sep, body = section.partition(']')
            if name.strip().startswith('mcp_servers.') and 'diloom' in body \
                    and re.search(r'["\']mcp["\']|mcp_server', body):
                found.append('Codex settings (~/.codex/config.toml)')
                break
    except OSError:
        pass
    return found


def check_mcp(project, home=None):
    found = mcp_declarations(project, home)
    if found:
        return check('mcp', 'ok', 'diloom mcp declared in %s' % ', '.join(found))
    return check('mcp', 'info', 'no agent is told to start diloom mcp (the specs served read-only)',
                 'claude mcp add diloom -- diloom mcp --repo %s' % project.code_root)


def check_model():
    conf = sl.llm_config()
    provider = conf['provider']
    if not sl.llm_available():
        return check('model', 'info', 'no model: everything runs except verdicts and generated prose',
                     'on a laptop, install Claude Code; in CI, set SPEC_LLM_API_KEY')
    shown = {'cmd': 'the command in SPEC_LLM_CMD', 'api': 'an API (%s, %s)' % (conf['base'], conf['model']),
             'claude-code': 'Claude Code on this machine (claude -p)'}.get(provider, provider)
    return check('model', 'ok', 'model calls go to %s' % shown)


def check_graph(project, built=None):
    import build_graph
    graph, g = built or build_graph.build(project.code_root)
    path = project.openspec('graph.json')
    text = json.dumps(graph, ensure_ascii=False, indent=1) + '\n'
    if g.errors:
        return check('graph', 'fail', '%d errors, %d warnings; first: %s' % (len(g.errors), len(g.warnings), g.errors[0]),
                     'diloom graph lists them')
    written = None
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            written = fh.read()
    if written != text:
        return check('graph', 'warn', '0 errors, %d warnings; openspec/graph.json is %s' % (
            len(g.warnings), 'absent' if written is None else 'not current'), 'diloom graph')
    return check('graph', 'ok', '0 errors, %d warnings, openspec/graph.json current' % len(g.warnings))


def check_proofs(graph):
    """The proofs recorded that no longer hold: stale (their code or wording changed), tests
    failed on the current code, journeys played on other code (connectors.setup.005)."""
    reqs = [n for n in graph['nodes'] if n.get('type') == 'requirement' and n.get('proof')]
    played = [n for n in graph['nodes'] if n.get('type') == 'journey' and n.get('played_on')]
    if not reqs and not played:
        return check('proofs', 'info', 'no test run nor journey recorded: no requirement is proved above tested',
                     'after a test run writing JUnit: diloom proofs stamp --results <junit.xml>')
    stale = [n['id'] for n in reqs if n['proof'].get('state') == 'stale']
    failed = [n['id'] for n in reqs if n['proof'].get('state') != 'stale' and n['proof'].get('result') == 'failed']
    other = [n['id'] for n in played if n['played_on'] == 'other code']
    if stale or failed or other:
        said = [(stale, 'proof(s) stale, their code or wording changed'), (failed, 'requirement(s) whose tests failed'),
                (other, 'journey(s) played on other code')]
        fixes = (['run the tests again, then diloom proofs stamp --results <junit.xml>'] if stale or failed else []) \
            + (['play the journeys again'] if other else [])
        return check('proofs', 'warn', '; '.join('%d %s (%s)' % (len(ids), what, ', '.join(ids[:3]) + (', …' if len(ids) > 3 else ''))
                                                for ids, what in said if ids), '; '.join(fixes))
    passed = [n for n in reqs if n['proof'].get('result') == 'passed']
    current = [n for n in played if n['played_on'] == 'current']
    return check('proofs', 'ok', '%d requirement(s) proved by a run on the current code, %d journey(s) played on it'
                 % (len(passed), len(current)))


def run(project, home=None):
    """Every check, in order; the ones needing openspec/ only when it is there."""
    out = [check_python()]
    if out[0]['state'] == 'fail':
        return out
    out.append(check_specs(project))
    has_specs = os.path.isdir(project.openspec())
    out.append(check_profile(project))
    if has_specs:
        out.append(check_skills(project))
    out.append(check_mcp(project, home))
    out.append(check_model())
    if has_specs and out[1]['state'] != 'fail':
        try:
            import build_graph
            built = build_graph.build(project.code_root)
        except Exception as exc:        # the graph must not crash the doctor: say it
            out.append(check('graph', 'fail', 'the graph could not be built: %s' % exc, 'diloom graph'))
        else:
            out.append(check_graph(project, built))
            if not built[1].errors:
                out.append(check_proofs(built[0]))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom doctor', description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    checks = run(project)
    failed = any(c['state'] == 'fail' for c in checks)
    if args.json:
        print(json.dumps({'ready': not failed, 'checks': checks}, ensure_ascii=False, indent=1))
    else:
        for c in checks:
            print('%-5s %-8s %s' % (c['state'], c['check'], c['message']))
            if c['fix'] and c['state'] != 'ok':
                print('               -> %s' % c['fix'])
        print('ready' if not failed else 'not ready: fix what fails')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
