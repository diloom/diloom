#!/usr/bin/env python3
"""diloom init: scaffold openspec/ for an existing code base.

Detects the profile, proposes the units, role candidates and a product page,
writes the files and prints what to check. Nothing is overwritten unless
--force; the code itself is never modified (with --spec-root, nothing is
written in it at all).

    diloom init [--repo CODE] [--spec-root SPECS] [--product SLUG] [--force]
                   [--ci gitlab|github|gitea|bitbucket|none]
    diloom init --dry-run [--json]     what it would propose; writes nothing

The proposals are a starting point for the human step that follows: merge or
split units, rename roles, write the product vision. Lines marked TODO need
an answer before extracting.
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lib as sl  # noqa: E402

TEMPLATES = os.path.join(HERE, 'templates')

# Laravel folders that are layers, not business domains.
LARAVEL_LAYERS = {'Models', 'Http', 'Console', 'Providers', 'Support', 'Services',
                  'View', 'Exceptions', 'Enums', 'Casts', 'Rules', 'Jobs', 'Mail',
                  'Notifications', 'Policies', 'Actions', 'Livewire', 'Events',
                  'Listeners', 'Observers', 'Traits', 'Concerns', 'Contracts',
                  'Helpers', 'Exports', 'Imports', 'Collections', 'States', 'Pdf',
                  'Word', 'Spool', 'Routing', 'Filament', 'Nova', 'Broadcasting',
                  'Scopes', 'Data', 'DTO', 'Interfaces', 'Repositories'}
GENERIC_DIRS = {'Concerns', 'Traits', 'Components', 'Forms', 'Shared', 'Common',
                'Autocomplete', 'Exemples', 'Examples'}


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

def detect_profile(code_root):
    if glob.glob(os.path.join(code_root, '*', '__manifest__.py')):
        return 'odoo'
    composer = os.path.join(code_root, 'composer.json')
    if os.path.exists(composer):
        try:
            with open(composer, encoding='utf-8') as fh:
                data = json.load(fh)
        except ValueError:
            data = {}
        if 'laravel/framework' in (data.get('require') or {}):
            return 'laravel'
    import django_profile                   # before fastapi and nextjs: a Django back end beside a front end
    if django_profile.detect(code_root):
        return 'django'
    deps = ''
    for name in ('pyproject.toml', 'requirements.txt', 'requirements.in', 'setup.cfg', 'Pipfile'):
        path = os.path.join(code_root, name)
        if os.path.exists(path):
            with open(path, encoding='utf-8', errors='replace') as fh:
                deps += fh.read().lower()
    if re.search(r'(?:^|["\'\s])(?:fastapi|flask|starlette|quart|litestar)\b', deps):
        return 'fastapi'
    package = os.path.join(code_root, 'package.json')
    if os.path.exists(package):
        try:
            with open(package, encoding='utf-8') as fh:
                data = json.load(fh)
        except ValueError:
            data = {}
        if 'next' in {**(data.get('dependencies') or {}), **(data.get('devDependencies') or {})}:
            return 'nextjs'
    import python_profile                   # last: Python modules no framework above claims (profiles.python.001)
    if python_profile.detect(code_root):
        return 'python'
    return None


# What a profile is called in a sentence.
LABELS = {'odoo': 'Odoo', 'laravel': 'Laravel', 'nextjs': 'Next.js', 'django': 'Django',
          'fastapi': 'Python web application', 'python': 'Python'}
# Files at the top of an application: a folder holding none is not looked at as one.
MARKERS = {'composer.json', 'package.json', 'pyproject.toml', 'requirements.txt', 'requirements.in',
           'setup.cfg', 'setup.py', 'Pipfile', 'manage.py'}
NOT_AN_APP = {'node_modules', 'vendor', 'venv', 'env', 'build', 'dist', 'site-packages', '__pycache__',
              'tests', 'test', 'docs', 'doc', 'examples', 'fixtures', 'e2e'}


def propose_units(profile, code_root):
    """(units, files of each) of every profile but Odoo, whose units are its addons."""
    import django_profile
    import python_profile
    return {'laravel': propose_laravel_units, 'nextjs': propose_nextjs_units,
            'fastapi': propose_python_web_units, 'django': django_profile.propose_units,
            'python': python_profile.propose_units}[profile](code_root)


def unit_names(profile, code_root):
    if profile == 'odoo':
        return propose_odoo(code_root)[0]
    units, sizes = propose_units(profile, code_root)
    return [u for u in units if sizes.get(u, 1)]        # `socle` of a small project holds nothing


def applications_below(code_root, depth=3):
    """The applications kept side by side in a repository: (path, profile, units) of the folders,
    at most `depth` levels down, `diloom init` could be run on. One found, its own folders are left."""
    out, top = [], code_root.rstrip(os.sep).count(os.sep)
    for dirpath, dirs, files in os.walk(code_root):
        dirs[:] = sorted(d for d in dirs if d not in NOT_AN_APP and not d.startswith('.'))
        if dirpath != code_root and (MARKERS.intersection(files)
                                     or glob.glob(os.path.join(glob.escape(dirpath), '*', '__manifest__.py'))):
            profile = detect_profile(dirpath)
            units = unit_names(profile, dirpath) if profile else []
            if units:
                out.append((sl.relpath(dirpath, code_root), profile, units))
                dirs[:] = []
        if dirpath.count(os.sep) - top >= depth:
            dirs[:] = []
    return out


def look(code_root, profile=None):
    """What `diloom init` would propose for a code base, nothing written: its profile and units,
    or, when it has none of its own, the applications found below it."""
    profile = profile or detect_profile(code_root)
    units = unit_names(profile, code_root) if profile else []
    below = [] if units else applications_below(code_root)
    return {'code_root': code_root, 'profile': profile, 'label': LABELS.get(profile, ''), 'units': units,
            'below': [{'path': path, 'profile': found, 'label': LABELS[found], 'units': names}
                      for path, found, names in below]}


def said(seen):
    """The answer of `look` in words."""
    def units(names):
        return '%d unit%s (%s%s)' % (len(names), '' if len(names) == 1 else 's', ', '.join(names[:5]),
                                     '...' if len(names) > 5 else '')
    if seen['units']:
        return '%s: %s' % (seen['label'], units(seen['units']))
    if seen['below']:
        return '\n'.join(['No application at the top of %s, but in the folders below it. Set up one of them:' % seen['code_root']]
                         + ['  diloom init --repo %s   # %s, %s' % (os.path.join(seen['code_root'], b['path']), b['label'],
                                                                    units(b['units'])) for b in seen['below']])
    if seen['profile']:
        return ('%s, but no unit to propose in %s: the code is not laid out the way diloom expects. Name the '
                'folders to describe under `units:` of openspec/config.yaml.' % (seen['label'], seen['code_root']))
    return NOTHING % seen['code_root']


NOTHING = ('Could not detect the profile: no code diloom can describe in %s. It describes Odoo addons '
           '(__manifest__.py), Laravel (composer.json), Next.js (package.json), Django, FastAPI and Flask '
           '(requirements.txt, pyproject.toml...) and Python modules. `diloom diff` reads what a change does '
           'without any of this. Another layout: --profile odoo|laravel|nextjs|fastapi|django|python.')


def propose_nextjs_units(code_root):
    """One unit per top-level route segment (app router or pages router),
    plus `api`, `components`, `lib` and `socle` as catch-all."""
    units, sizes = collections.OrderedDict(), {}
    base = 'src/' if os.path.isdir(os.path.join(code_root, 'src', 'app')) or os.path.isdir(
        os.path.join(code_root, 'src', 'pages')) else ''

    def count(rel):
        n = 0
        for dirpath, dirs, files in os.walk(os.path.join(code_root, rel)):
            dirs[:] = [d for d in dirs if d not in ('node_modules', '.next')]
            n += sum(f.endswith(('.ts', '.tsx', '.js', '.jsx')) for f in files)
        return n
    for router in ('app', 'pages'):
        root = os.path.join(code_root, base + router)
        if not os.path.isdir(root):
            continue
        for d in sorted(os.listdir(root)):
            full = os.path.join(root, d)
            if not os.path.isdir(full) or d in ('components', 'utils', 'lib', 'hooks', 'styles'):
                continue
            name = 'api' if d == 'api' else snake(re.sub(r'[\[\]().]', '', d)) or 'root'
            units.setdefault(name, []).append(base + router + '/' + d)
    shared = [p for p in ('components', 'app/components', 'lib', 'utils', 'app/utils', 'hooks')
              if os.path.isdir(os.path.join(code_root, base + p))]
    for p in shared:
        units.setdefault('components' if 'components' in p else 'lib', []).append(base + p)
    units['socle'] = [p for p in (base + 'app', base + 'pages', 'middleware.ts', 'src')
                      if os.path.exists(os.path.join(code_root, p))]
    for u, paths in units.items():
        sizes[u] = sum(count(p) if os.path.isdir(os.path.join(code_root, p)) else 1 for p in paths)
    return units, sizes


PY_SKIP = ('node_modules', '.venv', 'venv', 'build', 'dist', '.git', '__pycache__', 'site-packages')


def _front_roots(code_root):
    """Folders holding a JS front end (a package.json next to .vue/.tsx/.jsx sources)."""
    out = []
    for dirpath, dirs, files in os.walk(code_root):
        dirs[:] = [d for d in dirs if d not in PY_SKIP and not d.startswith('.')]
        if 'package.json' in files and dirpath != code_root or (
                dirpath == code_root and 'package.json' in files and glob.glob(os.path.join(dirpath, 'src', '**', '*.vue'),
                                                                               recursive=True)):
            rel = sl.relpath(dirpath, code_root)
            if glob.glob(os.path.join(dirpath, 'src', '**', '*.[vjt]*'), recursive=True):
                out.append('' if rel == '.' else rel)
            dirs[:] = []
    return out


def propose_python_web_units(code_root):
    """One unit per Python package of the application (src/<pkg> or <pkg>), and one per
    front end (its src/ folder): screens and the routes they call become capabilities
    of these units. Tests stay with the code they exercise (`tests:` lists them)."""
    units, sizes = collections.OrderedDict(), {}
    for base in ('src', ''):
        root = os.path.join(code_root, base)
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            if name in PY_SKIP or name.startswith(('.', '_')) or name in ('tests', 'test', 'docs', 'tools'):
                continue
            if os.path.exists(os.path.join(root, name, '__init__.py')):
                rel = os.path.join(base, name) if base else name
                n = sum(len(fs) for d, _ds, fs in os.walk(os.path.join(code_root, rel)) if '__pycache__' not in d)
                units[snake(name)] = [rel]
                sizes[snake(name)] = n
        if units:
            break
    if not units:                       # a small application: main.py and its folders, without packages
        import python_profile
        for name in sorted(os.listdir(code_root)):
            full = os.path.join(code_root, name)
            if (name in PY_SKIP or name.startswith(('.', '_')) or name in python_profile.LEFT_OUT
                    or name in python_profile.SETUP_MODULES or name in ('tools', 'env') or python_profile.is_test(name)):
                continue
            files = python_profile._count(full) if os.path.isdir(full) or name.endswith('.py') else 0
            if files:
                unit = snake(name[:-3] if os.path.isfile(full) else name)
                unit += '_module' if unit in units else ''
                units[unit], sizes[unit] = [name], files
    tests = next((t for t in ('tests', 'test') if os.path.isdir(os.path.join(code_root, t))), None)
    if tests and units:                 # tests stay with the code they exercise
        first = next(iter(units))
        units[first].append(tests)
    for front in _front_roots(code_root):
        src = os.path.join(front, 'src') if front else 'src'
        name = 'interface' if 'interface' not in units else snake(os.path.basename(front) or 'front')
        units[name] = [src]
        sizes[name] = sum(len([f for f in fs if f.endswith(('.vue', '.js', '.ts', '.tsx', '.jsx'))])
                          for _d, _ds, fs in os.walk(os.path.join(code_root, src)))
    return units, sizes


def propose_python_web_roles(code_root):
    """Role names the code asks for: `require("admin")`-like dependencies and
    `role IN ('a', 'b')` checks of a SQL schema."""
    found = collections.Counter()
    for dirpath, dirs, files in os.walk(code_root):
        dirs[:] = [d for d in dirs if d not in PY_SKIP and not d.startswith('.') and d != 'tests']
        for f in files:
            if not f.endswith('.py'):
                continue
            with open(os.path.join(dirpath, f), encoding='utf-8', errors='replace') as fh:
                text = fh.read()
            found.update(re.findall(r'require\w*\(\s*["\']([\w.-]+)["\']', text))
            for values in re.findall(r'\brole\w*\s+[^\n]*?IN\s*\(([^)]*)\)', text, re.I):
                found.update(re.findall(r"'([\w.-]+)'", values))
    return found


def snake(name):
    s = re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()
    return re.sub(r'[^a-z0-9_]', '_', s).strip('_')


def once_each(text):
    """roles.yml with each role once, the first kept: the code may name its roles `admin`, `user` or `system`, as diloom does."""
    seen, out = set(), []
    for block in filter(None, re.split(r'(?m)^(?=- id: |# )', text)):
        rid = block.split('\n', 1)[0] if block.startswith('- id: ') else None
        if rid is None or rid not in seen:
            out.append(block if block.endswith('\n') else block + '\n')
        seen.add(rid)
    return ''.join(out).rstrip('\n')


def kebab(name):
    return snake(name).replace('_', '-')


def _exists(code_root, rel):
    return os.path.exists(os.path.join(code_root, rel))


def _php_files(code_root, rel):
    base = os.path.join(code_root, rel)
    if os.path.isfile(base):
        return 1
    return sum(1 for _ in glob.iglob(os.path.join(base, '**', '*.php'), recursive=True))


def _stem(word):
    w = word.lower()
    for suffix in ('controller', 'component'):
        if w.endswith(suffix):
            w = w[:-len(suffix)]
    return w[:-1] if w.endswith('s') and len(w) > 4 else w


def propose_laravel_units(code_root):
    """Domains from app/Livewire/*, app/Http/Controllers/*, non-layer app/*
    folders; each gathers the matching controllers, views, routes and tests.
    Models, enums and migrations form `donnees`; everything else falls into
    `socle` (the longest path prefix wins, so it only catches leftovers)."""
    domains = collections.OrderedDict()

    def add(name, rel):
        if name in GENERIC_DIRS or not _exists(code_root, rel):
            return
        domains.setdefault(name, [])
        if rel not in domains[name]:
            domains[name].append(rel)

    for base in ('app/Livewire', 'app/Http/Controllers', 'app'):
        full = os.path.join(code_root, base)
        if not os.path.isdir(full):
            continue
        for entry in sorted(os.listdir(full)):
            if os.path.isdir(os.path.join(full, entry)) and not entry.startswith('.'):
                if base == 'app' and entry in LARAVEL_LAYERS:
                    continue
                add(entry, '%s/%s' % (base, entry))

    # Controllers and actions at the root, matched to a domain by name.
    stems = {_stem(d): d for d in domains}
    for folder in ('app/Http/Controllers', 'app/Actions'):
        for path in sorted(glob.glob(os.path.join(code_root, folder, '*.php'))):
            fname = os.path.basename(path)[:-4]
            words = re.findall(r'[A-Z][a-z]+', fname)
            for w in words:
                d = stems.get(_stem(w))
                if d:
                    add(d, '%s/%s.php' % (folder, fname))
                    break

    for d in list(domains):
        for rel in ('resources/views/livewire/%s' % kebab(d), 'resources/views/%s' % kebab(d),
                    'resources/views/%s' % d.lower(), 'resources/views/pages/%s' % kebab(d),
                    'routes/%s.php' % d.lower(), 'routes/pages/%s.php' % d.lower(),
                    'tests/Feature/%s' % d, 'tests/Unit/%s' % d):
            add(d, rel)

    units = collections.OrderedDict()
    for d, paths in domains.items():
        units[snake(d)] = paths
    data = [p for p in ('app/Models', 'app/Enums', 'app/Casts', 'database/migrations')
            if _exists(code_root, p)]
    if data:
        units['donnees' if 'donnees' not in units else 'data_model'] = data
    units['socle'] = [p for p in ('app', 'routes', 'resources/views', 'tests')
                      if _exists(code_root, p)]
    sizes = {u: sum(_php_files(code_root, p) for p in ps) for u, ps in units.items()}
    return units, sizes


def propose_laravel_roles(code_root):
    """Role candidates: spatie roles, permission prefixes, auth presence."""
    text = ''
    for path in glob.iglob(os.path.join(code_root, '**', '*.php'), recursive=True):
        if '/vendor/' in path or '/node_modules/' in path or '/storage/' in path:
            continue
        try:
            text += open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
    roles = collections.Counter(re.findall(r"(?:hasRole|assignRole|role:)\(?['\"]?([\w.-]+)", text))
    perms = collections.Counter(re.findall(r"(?:->can|@can|hasPermissionTo|can:)\(?['\"]([\w.-]+)", text))
    prefixes = collections.Counter(p.split('.')[0] for p in perms)
    public = bool(re.search(r"Route::(get|post)\(", open(os.path.join(code_root, 'routes', 'web.php'),
                                                        encoding='utf-8').read())) \
        if _exists(code_root, 'routes/web.php') else False
    has_auth = "'auth'" in text or '"auth"' in text
    return roles, prefixes, public, has_auth


def propose_odoo(code_root):
    modules = sorted(os.path.basename(os.path.dirname(p)) for p in
                     glob.glob(os.path.join(code_root, '*', '__manifest__.py')))
    groups = collections.Counter()
    for path in glob.glob(os.path.join(code_root, '*', 'security', 'ir.model.access.csv')):
        with open(path, encoding='utf-8', errors='replace') as fh:
            for row in csv.DictReader(fh):
                g = (row.get('group_id:id') or '').strip()
                if g:
                    groups[g] += 1
    return modules, groups


def split_big_addons(code_root):
    """`units:` lines cutting each addon above the threshold into parts."""
    import split_odoo
    project = sl.configure(code_root)
    project.profile, project.units = 'odoo', {}      # a config being rewritten is not read
    lines = []
    for module in split_odoo.too_big(project):
        parts, left = split_odoo.propose(project, module)
        if len(parts) > 1:
            lines += split_odoo.yaml_lines(module, parts, left)
    return lines


def readme_summary(code_root):
    for name in ('README.md', 'README.rst', 'readme.md'):
        path = os.path.join(code_root, name)
        if os.path.exists(path):
            with open(path, encoding='utf-8', errors='replace') as fh:
                lines = [l.strip() for l in fh]
            title = next((l.lstrip('# ').strip() for l in lines if l.startswith('#')), '')
            start = next((i for i, l in enumerate(lines)
                          if l and not l.startswith(('#', '!', '[', '<', '-', '|', '`'))), None)
            if start is None:
                return title, ''
            para = []           # the whole first paragraph, not its first line
            for l in lines[start:]:
                if not l or l.startswith(('#', '-', '|', '`', '<')):
                    break
                para.append(l)
            return title, ' '.join(para)
    return '', ''


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def write(path, text, force, written, skipped):
    if os.path.exists(path) and not force:
        skipped.append(path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    written.append(path)


def ci_file(name, folder):
    """A template of CI, for an application in a folder of its repository (`backend/`): its commands run there, and what
    the CI keeps is looked for there. `folder` is '' when the application is the repository."""
    with open(os.path.join(TEMPLATES, name), encoding='utf-8') as fh:
        text = fh.read()
    if not folder:
        return text
    out, slug = [], re.sub(r'[^A-Za-z0-9_-]+', '-', folder.strip('/'))
    for line in text.split('\n'):
        line = re.sub(r'(?<![\w./-])(public/index\.html|spec-drift-report\.md|spec-drift\.json|openspec/changes/)(?=[,\]]|$)', folder + r'\1', line) \
            if 'diloom ' not in line else line
        line = re.sub(r'(path: |paths: \[)\.spec-drift-cache', r'\1%s.spec-drift-cache' % folder, line)
        line = re.sub(r'^(  |)(spec-drift):$', r'\1\2-%s:' % slug, line)
        line = re.sub(r'(name: |key: |keys: )spec-drift\b', r'\1spec-drift-%s' % slug, line)
        out.append(line)
        if line == '    continue-on-error: true':
            out += ['    defaults:', '      run:', '        working-directory: %s' % folder.rstrip('/')]
        elif re.match(r'\s+(?:script):$', line):
            out.append(re.match(r'\s+', line).group(0) + '%s- cd %s' % ('  ', folder.rstrip('/')))
    return '\n'.join(out)


IGNORED = ('# Generated, regenerable\nspecs/*/_facts.json\nspecs/*/_prompt.md\nspecs/*/_entries.*\nspecs/*/_skeleton.md\n'
           'specs/*/_bundle/\nspecs/**/spec.draft.md\nspecs/*/_nodes_candidates.md\n')


def show_changes(path, updated):
    """An openspec/.gitignore written by an earlier diloom hid openspec/changes/ from git, the changes of
    OpenSpec with it: that line is taken out (connectors.init.009). False when there is nothing to take out."""
    if not os.path.exists(path):
        return False
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    if not text.startswith('# Generated, regenerable\n') or '\n/changes/\n' not in text:
        return False
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text.replace('\n/changes/\n', '\n', 1))
    updated.append((path, 'the changes of OpenSpec are no longer hidden from git'))
    return True


# `openspec archive` prints it to the assistant (operations.archive.guidance of openspec/config.yaml)
ARCHIVE_GUIDANCE = ('After the archive, link the requirements to the code: run `diloom link --delegate`, answer its request, '
                    'run `diloom link --collect`, then show the user the links proposed. Run `diloom link --accept` only '
                    'once the user agrees.')


def complete_config(path, lines, updated):
    """A config.yaml without `profile:` is OpenSpec's: diloom's keys are added at its end, what it holds is
    kept (connectors.init.008). False when it is missing, unreadable or already diloom's."""
    if not os.path.exists(path):
        return False
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    try:
        conf = sl.load_yaml(text) or {}
    except Exception:       # a YAML error of any kind: `diloom doctor` says it
        return False
    if not isinstance(conf, dict) or 'profile' in conf:
        return False
    block, keep = [], True
    for line in lines[2:]:      # the two lines of comment say the file is generated: this one is not
        key = re.match(r'^(\w+):', line)
        if key:
            keep = key.group(1) not in conf
        if keep:
            block.append(line)
    if 'operations' not in conf:
        block += ['', '# What the assistant is told when it archives a change with OpenSpec.', 'operations:', '  archive:',
                  '    guidance:', '      - %s' % json.dumps(ARCHIVE_GUIDANCE)]
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text.rstrip('\n') + '\n\n# diloom: how to read the code (diloom init). Review the units.\n'
                 + '\n'.join(block) + '\n')
    updated.append((path, 'the keys of diloom added, yours kept'))
    return True


def openspec_specs(spec_root):
    """The specs already there in OpenSpec's own layout: their folders under openspec/specs/."""
    base = os.path.join(spec_root, 'openspec', 'specs')
    out = []
    for dirpath, dirs, files in os.walk(base):
        dirs.sort()
        if 'spec.md' in files and not sl.read_front_matter(os.path.join(dirpath, 'spec.md')).get('id'):
            out.append(sl.relpath(dirpath, base))
    return out


def yaml_list(items, indent):
    pad = ' ' * indent
    return '[' + (',\n' + pad).join(items) + ']'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder that will hold openspec/ (default: the code root)')
    parser.add_argument('--product', help='product slug (default: from the folder name)')
    parser.add_argument('--profile', choices=('odoo', 'laravel', 'nextjs', 'fastapi', 'django', 'python'))
    parser.add_argument('--ci', choices=('gitlab', 'github', 'gitea', 'bitbucket', 'none'))
    parser.add_argument('--force', action='store_true', help='overwrite existing files')
    parser.add_argument('--tools', default='detect',
                        help='coding assistants to install the diloom skills for: ids '
                             '(claude,codex,cursor,...), detect (default), all or none; see `diloom tools`')
    parser.add_argument('--dry-run', action='store_true', help='say what would be proposed, write nothing')
    parser.add_argument('--json', action='store_true', help='with --dry-run: the answer in JSON')
    args = parser.parse_args(argv)
    if args.json and not args.dry_run:
        parser.error('--json goes with --dry-run')
    code_root = os.path.abspath(args.repo)
    if not os.path.isdir(code_root):
        print('No folder %s.' % code_root)
        return 2
    if args.dry_run:
        seen = look(code_root, args.profile)
        print(json.dumps(seen, indent=1) if args.json else said(seen))
        return 0 if seen['units'] else 2
    spec_root = os.path.abspath(args.spec_root) if args.spec_root else code_root
    outside = spec_root != code_root
    profile = args.profile or detect_profile(code_root)
    if not profile or not args.profile and not unit_names(profile, code_root):
        seen = look(code_root)
        if not seen['profile'] or seen['below']:    # nothing to describe here: no file is written
            print(said(seen))
            return 2
    slug = args.product or re.sub(r'[^a-z0-9-]+', '-', os.path.basename(code_root).lower()).strip('-')
    openspec = os.path.join(spec_root, 'openspec')
    written, skipped, updated = [], [], []
    from_openspec = openspec_specs(spec_root)
    title, para = readme_summary(code_root)

    # -- config.yaml --------------------------------------------------------
    lines = ['# diloom project. Generated by `diloom init`: review the units,',
             '# then run `diloom estimate` before extracting.',
             'profile: %s' % profile]
    if outside:
        rel = sl.relpath(code_root, spec_root)
        if rel.count('..') > 2:  # far apart: an absolute path reads better
            home = os.path.expanduser('~')
            rel = '~' + code_root[len(home):] if code_root.startswith(home + os.sep) else code_root
        lines.append('code_root: %s' % rel)
    lines += ['language: English']
    names = []
    if profile in ('laravel', 'nextjs', 'fastapi', 'django', 'python'):
        units, sizes = propose_units(profile, code_root)
        lines += (['tests: [tests/]'] if profile in ('laravel', 'fastapi', 'python') else []) + ['units:',
                  '  # unit: [path prefixes]  -- the longest prefix wins, so `socle`',
                  '  # only keeps what no other unit claims. Merge small units, split',
                  '  # big ones (see `diloom estimate`).']
        for unit, paths in units.items():
            lines.append('  %s: %s   # %d %s files' % (
                unit, yaml_list(paths, len(unit) + 5), sizes.get(unit, 0),
                {'laravel': 'PHP', 'nextjs': 'JS/TS', 'fastapi': 'source', 'django': 'source',
                 'python': 'Python'}[profile]))
        names = list(units)
    else:
        modules, groups = propose_odoo(code_root)
        lines.append('# units: one per Odoo addon, found automatically (%d addons).' % len(modules))
        names = modules
        split = split_big_addons(code_root)
        if split:
            lines += ['# Addons too big for one pass are cut into parts (`diloom split`):',
                      '# what no part claims stays in the addon.', 'units:'] + split
    config = sl.config_path(spec_root)
    if args.force or not complete_config(config, lines, updated):
        write(config, '\n'.join(lines) + '\n', args.force, written, skipped)

    # -- roles.yml ----------------------------------------------------------
    roles = ['# Roles: user profiles, mapped to groups / permissions / positions.',
             '# TODO: keep the real ones, give them a title and a description.']
    if profile == 'laravel':
        spatie, prefixes, public, has_auth = propose_laravel_roles(code_root)
        if public:
            roles += ['- id: role.visitor', '  title: Visitor',
                      '  description: Person using the public pages without an account.',
                      '  access: "none"', '  odoo_groups: []']
        if has_auth:
            roles += ['- id: role.user', '  title: Signed-in user',
                      '  description: TODO who signs in and what for.',
                      '  access: "an account"', '  odoo_groups: []']
        for name, n in spatie.most_common(12):
            roles += ['- id: role.%s' % kebab(name).replace('.', '-'), '  title: %s' % name,
                      '  description: TODO (role used %d times in the code)' % n,
                      '  access: "role %s"' % name, '  odoo_groups: [%s]' % name]
        if prefixes:
            roles.append('# Permission areas seen in the code (can/@can): %s' % ', '.join(
                '%s (%d)' % kv for kv in prefixes.most_common(15)))
        roles.append('- id: role.admin\n  title: Administrator\n  description: TODO\n'
                     '  access: "TODO"\n  odoo_groups: []')
    elif profile == 'fastapi':
        roles += ['- id: role.visitor', '  title: Visitor',
                  '  description: Person calling the public routes (sign-in page) without a session.',
                  '  access: "none"', '  grants: []']
        for name, n in propose_python_web_roles(code_root).most_common(12):
            roles += ['- id: role.%s' % kebab(name).replace('.', '-'), '  title: %s' % name,
                      '  description: TODO (asked for %d times in the code)' % n,
                      '  access: "role %s"' % name, '  grants: [%s]' % name]
        roles += ['- id: role.system', '  title: System',
                  '  description: Command line, scheduled and background runs (no journey).',
                  '  access: "server"', '  journeys: false']
    elif profile == 'django':
        import django_profile
        perms, staff = django_profile.propose_roles(code_root)
        roles += ['- id: role.visitor', '  title: Visitor',
                  '  description: Person calling the public routes without signing in.',
                  '  access: "none"', '  grants: []',
                  '- id: role.user', '  title: Signed-in user',
                  '  description: TODO who signs in and what for.',
                  '  access: "an account"', '  grants: [IsAuthenticated, login_required]']
        for name, n in perms.most_common(12):
            roles += ['- id: role.%s' % kebab(name.split('.')[-1]), '  title: %s' % name,
                      '  description: TODO (permission asked for %d times in the code)' % n,
                      '  access: "permission %s"' % name, '  grants: [%s]' % name]
        if staff:
            roles += ['- id: role.admin', '  title: Administrator',
                      '  description: TODO staff members (IsAdminUser, is_staff).',
                      '  access: "staff"', '  grants: [IsAdminUser, staff_member_required]']
        roles += ['- id: role.system', '  title: System',
                  '  description: Management commands, signals and background tasks (no journey).',
                  '  access: "server"', '  journeys: false']
    elif profile == 'python':
        roles += ['- id: role.operator', '  title: Operator',
                  '  description: TODO who runs the scripts, pipelines or commands.',
                  '  access: "server"', '  grants: []']
    elif profile == 'nextjs':
        roles += ['- id: role.visitor', '  title: Visitor',
                  '  description: Person using the pages without an account.',
                  '  access: "none"', '  odoo_groups: []',
                  '- id: role.user', '  title: Signed-in user',
                  '  description: TODO who signs in and what for (or delete).',
                  '  access: "an account"', '  odoo_groups: []']
    else:
        for group, n in groups.most_common(10):
            rid = 'role.' + kebab(group.split('.')[-1].replace('group_', ''))
            roles += ['- id: %s' % rid, '  title: TODO', '  description: TODO (group used in %d ACL rows)' % n,
                      '  access: "group %s"' % group, '  odoo_groups: [%s]' % group]
    write(os.path.join(openspec, 'roles.yml'), once_each('\n'.join(roles)) + '\n', args.force, written, skipped)

    # -- product ------------------------------------------------------------
    product = ['---', 'id: product.%s' % slug, 'type: product',
               'title: "%s"' % (title or slug).replace('"', "'"), 'status: draft',
               'modules: [%s]' % ', '.join(names[:40]), 'indicators: []', '---',
               '# %s' % (title or slug), '', '## Vision', '',
               (para or 'TODO: what the product does, for whom.'), '',
               'TODO: check and complete this vision with the product owner.', '',
               '## Objectives', '', '- TODO', '']
    write(os.path.join(openspec, 'products', '%s.md' % slug), '\n'.join(product),
          args.force, written, skipped)
    os.makedirs(os.path.join(openspec, 'journeys'), exist_ok=True)
    ignore = os.path.join(openspec, '.gitignore')
    if not show_changes(ignore, updated):
        write(ignore, IGNORED, args.force, written, skipped)

    # -- CI -----------------------------------------------------------------
    ci = args.ci
    if ci is None:
        import forge
        ci = 'none' if outside else forge.detect(code_root)   # 'none' for an unknown host
    folder = '' if outside else sl.folder_in_git(code_root)
    if ci == 'gitlab':
        write(os.path.join(openspec, 'ci', 'gitlab-spec-drift.yml'),
              ci_file('gitlab-ci.yml', folder),
              args.force, written, skipped)
    elif ci in ('github', 'gitea'):
        # Gitea / Forgejo Actions run the GitHub workflow syntax from .gitea/workflows.
        # the forge reads them at the top of the repository only, one file for each application
        top = os.path.normpath(os.path.join(code_root, *['..'] * folder.count('/')))
        name = 'spec-drift%s.yml' % (re.sub(r'[^A-Za-z0-9_-]+', '-', '-' + folder.strip('/')) if folder else '')
        write(os.path.join(top, '.github' if ci == 'github' else '.gitea', 'workflows', name),
              ci_file('github-workflow.yml', folder),
              args.force, written, skipped)
    elif ci == 'bitbucket':
        write(os.path.join(openspec, 'ci', 'bitbucket-spec-drift.yml'),
              ci_file('bitbucket-pipelines.yml', folder),
              args.force, written, skipped)

    # -- skills for the coding assistants (they answer the delegated requests) --
    import assistants
    tools = assistants.resolve(spec_root, args.tools)
    for line in assistants.install(spec_root, tools):
        written.append(os.path.join(spec_root, line.split(' -> ')[0]))

    # -- summary ------------------------------------------------------------
    print('profile: %s · %d unit(s) proposed · specs in %s%s' % (
        profile, len(names), openspec, ' (outside the code)' if outside else ''))
    for p in written:
        print('  written  %s' % sl.relpath(p, spec_root))
    for p, why in updated:
        print('  updated  %s (%s)' % (sl.relpath(p, spec_root), why))
    for p in skipped:
        print('  kept     %s (exists; --force to overwrite)' % sl.relpath(p, spec_root))
    at = '' if code_root == os.getcwd() and not outside else (
        ' --repo %s' % shlex.quote(args.repo) + (' --spec-root %s' % shlex.quote(args.spec_root) if outside else ''))
    if from_openspec:
        print('''
%d spec%s of OpenSpec already here (%s). They stay as they are:
  diloom link%s
     Gives each requirement an id and shows the code and the tests it could be linked to. Your coding
     assistant proposes the links when asked to "link the specs to the code"; you accept them.''' % (
            len(from_openspec), '' if len(from_openspec) == 1 else 's',
            ', '.join(from_openspec[:5]) + ('...' if len(from_openspec) > 5 else ''), at))
    print('''
Next:
  1. diloom estimate%s
     The size of each unit, what extracting it takes, and a small one to start with.
  2. diloom bundle <unit> --run%s
     A model reads that unit and writes its requirements. Without --run, or in CI: see the README.
     The code it reads is sent to a model provider: use a self-hosted one if it must not leave.
  3. diloom graph%s
     Checks what was written; then read it in VS Code, or on the site of `diloom render --site public`.
To adjust when you want: the units in openspec/config.yaml, and the TODO lines of
roles.yml (or `diloom roles describe --run`) and products/%s.md.%s''' % (
        at, at, at, slug,
        {'gitlab': '\nCI: include %sopenspec/ci/gitlab-spec-drift.yml in .gitlab-ci.yml.' % folder,
         'bitbucket': '\nCI: copy the step of %sopenspec/ci/bitbucket-spec-drift.yml into bitbucket-pipelines.yml.' % folder
         }.get(ci, '')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
