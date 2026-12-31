#!/usr/bin/env python3
"""Product compositions, module sources and parameters: a product assembled
from modules that may live in other repositories, at pinned versions, with
variants.

    diloom composition [--json]     what each product is made of: modules,
                                    where they come from (and at which commit),
                                    what does not apply, the parameter values

A product repository holds the product's specs (openspec/products, roles.yml,
journeys/, validations/) and its composition, one file per product:

    openspec/composition.yml            the only product of the spec root, or
    openspec/compositions/<slug>.yml    one per product

    product: product.archives          # optional with a single product
    modules:
      - module: archives
        from: modules/archives   # a folder holding the module's code and its
                                         # openspec/ -- usually a git submodule, whose
                                         # pointer pins the version; absent = this root
      - module: shop_credits
        from: modules/shop-addons
        not_applicable:                  # variant A: what this product does not use
          - id: cap.shop_credits.expiry
            reason: "Credits never expire in this product."
      - module: base
        external: true                   # third-party code: no spec expected
    parameters:                          # variant B: values of the modules' parameters
      archives.admin_group: Office-Admin

A module declares its parameters next to its specs, in
openspec/specs/<module>/_parameters.yml (in its own repository):

    - id: archives.admin_group
      title: Windows group of the administrators
      type: text                 # text | yes/no | number | choice (+ choices: [...])
      default: Archives-Admin
      code: src/archives/config.py::DEFAULTS   # anchor, checked like a requirement's
      setting: "[groups] admin in archives.toml"

and a requirement names the ones it depends on (`- Parameters:`, then the id between backquotes) and
may quote them in its statement as {short_name}. A rule that differs for one
product and the code cannot do both is not a variant: change the module (a new
parameter) or add a product requirement.
"""
import argparse
import contextlib
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

PARAM_TYPES = ('text', 'yes/no', 'number', 'choice')


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def _files(project):
    out = []
    single = project.openspec('composition.yml')
    if os.path.exists(single):
        out.append(single)
    out += sorted(glob.glob(project.openspec('compositions', '*.yml')))
    return out


def load(project):
    """[{product, path, modules: [{module, from, external, not_applicable}],
    parameters}] of every composition file of the spec root."""
    product_ids = [pid for pid, _u in project.products(compositions=False)]
    out = []
    for path in _files(project):
        with open(path, encoding='utf-8') as fh:
            data = sl.load_yaml(fh.read()) or {}
        pid = data.get('product')
        if not pid and os.path.basename(os.path.dirname(path)) == 'compositions':
            pid = 'product.' + os.path.basename(path)[:-4]
        if not pid and len(product_ids) == 1:
            pid = product_ids[0]
        modules = []
        for m in data.get('modules') or []:
            if isinstance(m, str):
                m = {'module': m}
            modules.append({'module': str(m.get('module') or ''), 'from': m.get('from') or '',
                            'external': bool(m.get('external')),
                            'not_applicable': [n if isinstance(n, dict) else {'id': n}
                                               for n in (m.get('not_applicable') or [])]})
        out.append({'product': pid, 'path': path, 'modules': modules,
                    'parameters': dict(data.get('parameters') or {})})
    return out


def units_of(project):
    """{product id: [units]} the compositions add to the products."""
    out = {}
    for comp in load(project):
        if comp['product']:
            out.setdefault(comp['product'], []).extend(
                m['module'] for m in comp['modules'] if m['module'])
    return out


class Source:
    """A folder holding modules (code + their openspec/): this spec root, or a
    submodule of it. `prefix` is prepended to its paths in the graph."""

    def __init__(self, project, rel, modules):
        self.rel = rel
        self.modules = set(modules)
        self.prefix = (rel.rstrip('/') + '/') if rel else ''
        root = os.path.join(project.spec_root, rel) if rel else None
        self.project = project if not rel else sl.Project(root, root)
        if rel and not os.path.exists(sl.config_path(root)):
            # no config of its own: an Odoo repository, specs inside the code
            self.project.profile = 'odoo'
        self.exists = not rel or os.path.isdir(root)
        self.pin = pin(project.spec_root, rel) if rel else None

    def specs(self):
        """spec.md files of the modules this source provides here (all of
        them for the spec root itself)."""
        if not self.exists:
            return []
        with using(self.project):
            paths = sl.find_specs(self.project.code_root)
        if not self.rel:
            return paths
        return [p for p in paths if sl.spec_module(p) in self.modules
                or sl.spec_module(p).split('__')[0] in self.modules]


def sources(project):
    """The spec root first, then each folder the compositions take modules from."""
    by_rel = {}
    for comp in load(project):
        for m in comp['modules']:
            if m['from'] and not m['external']:
                by_rel.setdefault(m['from'].rstrip('/'), set()).add(m['module'])
    return [Source(project, '', [])] + [Source(project, rel, mods) for rel, mods in sorted(by_rel.items())]


def all_specs(project):
    """[(spec.md path, the Project it belongs to)] across the sources."""
    out = []
    for src in sources(project):
        out += [(p, src.project) for p in src.specs()]
    return out


@contextlib.contextmanager
def using(project):
    """Make `project` the current one (anchors and units are read through it)."""
    previous = sl.PROJECT
    sl.PROJECT = project
    try:
        yield project
    finally:
        sl.PROJECT = previous


def pin(spec_root, rel):
    """{commit, url} of a submodule (the commit its pointer names in HEAD of
    the spec repository), or {} when it is a plain folder."""
    res = subprocess.run(['git', '-C', spec_root, 'ls-tree', 'HEAD', '--', rel],
                         capture_output=True, text=True)
    m = re.match(r'^160000 commit ([0-9a-f]{40})\t', res.stdout) if res.returncode == 0 else None
    if not m:
        return {}
    url = ''
    gm = os.path.join(spec_root, '.gitmodules')
    if os.path.exists(gm):
        res = subprocess.run(['git', 'config', '-f', gm, '--get-regexp', r'submodule\..*\.path'],
                             capture_output=True, text=True)
        for line in res.stdout.splitlines():
            key, _sep, path = line.partition(' ')
            if path.strip().rstrip('/') == rel:
                url = subprocess.run(['git', 'config', '-f', gm, key[:-len('.path')] + '.url'],
                                     capture_output=True, text=True).stdout.strip()
    return {'commit': m.group(1), 'url': url}


def parameters(project):
    """{parameter id: declaration + module + path} of every module of the
    spec root (each source reads its own)."""
    out = {}
    for path in glob.glob(project.openspec('specs', '*', '_parameters.yml')):
        module = os.path.basename(os.path.dirname(path))
        with open(path, encoding='utf-8') as fh:
            data = sl.load_yaml(fh.read()) or []
        for p in data if isinstance(data, list) else []:
            if isinstance(p, dict) and p.get('id'):
                out[str(p['id'])] = dict(p, module=module, path=path)
    return out


def short(param_id):
    return param_id.rsplit('.', 1)[-1]


def check_value(decl, value):
    """'' when `value` fits the parameter's type, else why not."""
    kind = decl.get('type', 'text')
    if kind == 'yes/no' and not isinstance(value, bool):
        return 'yes/no expected'
    if kind == 'number' and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return 'a number expected'
    if kind == 'choice' and value not in (decl.get('choices') or []):
        return 'one of %s expected' % ', '.join(map(str, decl.get('choices') or []))
    if kind == 'text' and not isinstance(value, str):
        return 'text expected (quote it)'
    return ''


def fill(statement, params, values=None):
    """The statement with {short_name} replaced by the product's value, else
    the default; unknown names stay as written."""
    by_short = {short(pid): pid for pid in params}

    def sub(m):
        pid = by_short.get(m.group(1))
        if not pid:
            return m.group(0)
        value = (values or {}).get(pid, params[pid].get('default'))
        if isinstance(value, bool):
            value = 'yes' if value else 'no'
        return '**%s**' % value if value is not None else m.group(0)
    return re.sub(r'\{([a-z][a-z0-9_]*)\}', sub, statement or '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    comps = load(project)
    srcs = {s.rel: s for s in sources(project)}
    if args.json:
        print(json.dumps({'compositions': [{k: v for k, v in c.items() if k != 'path'} for c in comps],
                          'sources': {rel: {'exists': s.exists, 'pin': s.pin, 'modules': sorted(s.modules)}
                                      for rel, s in srcs.items() if rel}}, indent=1, ensure_ascii=False))
        return 0
    if not comps:
        print('no composition: openspec/composition.yml or openspec/compositions/<product>.yml')
        return 0
    for c in comps:
        print('%s  (%s)' % (c['product'] or '?', os.path.relpath(c['path'], project.spec_root)))
        for m in c['modules']:
            src = srcs.get(m['from'].rstrip('/')) if m['from'] else None
            where = 'external' if m['external'] else (m['from'] or 'this repository')
            if src and src.pin:
                where += ' @ %s' % src.pin['commit'][:8]
            elif src and not src.exists:
                where += ' (missing: git submodule update --init?)'
            print('    %-28s %s%s' % (m['module'], where,
                                       ' · %d not applicable' % len(m['not_applicable'])
                                       if m['not_applicable'] else ''))
        for pid, value in sorted(c['parameters'].items()):
            print('    %s = %s' % (pid, json.dumps(value, ensure_ascii=False)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
