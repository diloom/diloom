#!/usr/bin/env python3
"""diloom language server: the spec <-> code link inside any LSP editor.

    diloom lsp [--spec-root SPECS]     (stdio; started by the editor extension)

Features, all read from openspec/graph.json (no model call):

- code files: hover on a symbol shows the requirements it implements (plain
  language when the narrative has it, status, suspects); a code lens above each
  specified symbol; "find references" lists the requirements in the spec files;
  Suspect lines are shown as information diagnostics on the symbol.
- spec files (openspec/specs/**/spec.md): `check` errors and warnings as
  diagnostics on save; "go to definition" on an anchor opens the code.
- journey files (openspec/journeys/*.md): unknown role, capability or
  requirement ids as diagnostics; completion of those ids (after `role:`, in
  `capabilities:` and in a step's `requirements:`); hover on a requirement id.

The graph is reloaded when openspec/graph.json changes on disk. Requires
`pip install pygls` (the `lsp` extra).
"""
import argparse
import json
import logging
import os
import re
import sys
from urllib.parse import unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402

ANCHOR_RE = re.compile(r'`([^`]+)`')
LOC_RE = re.compile(r'^(?P<path>[^\s:]+):(?P<line>\d+)\s+(?P<msg>.*)$')
JOURNEY_ID_RE = re.compile(r'(?<![\w.])((?:role|cap)\.[\w.-]+|[a-z0-9_]+\.[a-z0-9_]+\.\d{3})(?![\w.])')


def _front_matter_lines(text):
    """Lines of the front matter (0-based numbers), without its --- fences."""
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return []
    out = []
    for n, line in enumerate(lines[1:], start=1):
        if line.strip() == '---':
            break
        out.append((n, line))
    return out


def _section(lines, n):
    """Key a front matter line belongs to: role, capabilities, requirements, or ''."""
    for _m, line in reversed([x for x in lines if x[0] <= n]):
        key = re.match(r'^\s*(?:-\s+)?([a-z_]+)\s*:', line)
        if key and key.group(1) in ('role', 'capabilities', 'requirements', 'steps', 'text', 'id',
                                    'title', 'goal', 'product', 'status', 'type'):
            return key.group(1)
    return ''


def journey_problems(text, reqs, caps, roles):
    """[(line, message)]: ids of a journey file that are not in the graph."""
    out = []
    lines = _front_matter_lines(text)
    for n, line in lines:
        section = _section(lines, n)
        for m in JOURNEY_ID_RE.finditer(line):
            ident = m.group(1)
            if ident.startswith('role.'):
                if section == 'role' and ident not in roles:
                    out.append((n, m.start(1), m.end(1), '%s is not in openspec/roles.yml' % ident))
            elif ident.startswith('cap.'):
                if ident not in caps:
                    out.append((n, m.start(1), m.end(1), '%s is not a capability' % ident))
            elif section == 'requirements' and ident not in reqs:
                out.append((n, m.start(1), m.end(1), '%s is not a requirement' % ident))
    return out


def journey_completions(text, line_no, reqs, caps, roles):
    """(kind, ids) to offer at a line of a journey file."""
    lines = _front_matter_lines(text)
    if not any(n == line_no for n, _l in lines):
        return '', []
    section = _section(lines, line_no)
    if section == 'role':
        return 'role', sorted(roles)
    if section == 'capabilities':
        return 'capability', sorted(caps)
    if section == 'requirements':
        return 'requirement', sorted(reqs)
    return '', []


def uri_to_path(uri):
    return unquote(urlparse(uri).path)


def path_to_uri(path):
    from pathlib import Path
    return Path(path).resolve().as_uri()


class SpecIndex:
    """What the editor needs from the graph, reloaded when graph.json changes."""

    def __init__(self, project):
        self.project = project
        self.mtime = None
        self.code = {}          # symbol key -> [requirement ids]
        self.reqs = {}          # requirement id -> node
        self.caps = {}          # capability id -> node
        self.roles = {}         # role id -> node
        self.plain = {}         # requirement id -> plain-language text
        self.missing = None     # parser extra not installed (laravel, nextjs)
        self.reload()

    def graph_path(self):
        return self.project.openspec('graph.json')

    def reload(self, force=False):
        path = self.graph_path()
        if not os.path.exists(path):
            return
        mtime = os.path.getmtime(path)
        if not force and mtime == self.mtime:
            return
        with open(path, encoding='utf-8') as fh:
            graph = json.load(fh)
        self.code = graph.get('index', {}).get('code', {})
        self.reqs = {n['id']: n for n in graph.get('nodes', []) if n.get('type') == 'requirement'}
        self.caps = {n['id']: n for n in graph.get('nodes', []) if n.get('type') == 'capability'}
        self.roles = {n['id']: n for n in graph.get('nodes', []) if n.get('type') == 'role'}
        self.plain = {}
        narrative = os.path.join(self.project.spec_root, 'openspec', 'narrative.json')
        if os.path.exists(narrative):
            with open(narrative, encoding='utf-8') as fh:
                for key, val in json.load(fh).items():
                    if key.startswith('rules:'):
                        for rule in (val.get('output') or {}).get('rules', []) or []:
                            if rule.get('id') and rule.get('text'):
                                self.plain[rule['id']] = rule['text']
        self.mtime = mtime

    # -- code side ------------------------------------------------------------
    def rel(self, path):
        try:
            rel = os.path.relpath(path, self.project.code_root)
        except ValueError:
            return None
        return None if rel.startswith('..') else rel.replace(os.sep, '/')

    def symbols(self, rel, text):
        try:
            return sl.parse_source(rel, text)
        except ImportError as exc:  # tree-sitter extra missing: say so once
            self.missing = self.missing or str(exc)
            return []
        except Exception:  # an editor buffer may be mid-edit
            return []

    def requirements_of(self, key):
        ids = list(self.code.get(key, []))
        path, _, name = key.partition('::')
        cls = name.split('.')[0]
        for wild in ('%s::%s.*' % (path, cls), '%s::*' % path):
            ids += [i for i in self.code.get(wild, []) if i not in ids]
        return ids

    def symbol_at(self, syms, line):
        best = None
        for s in syms:
            if s.kind in ('class', 'field', 'constant') or not (s.start <= line <= s.end):
                continue
            if best is None or s.end - s.start < best.end - best.start:
                best = s
        return best

    def spec_location(self, rid):
        node = self.reqs.get(rid)
        if not node or not node.get('source'):
            return None
        path, _, line = node['source'].rpartition(':')
        return os.path.normpath(os.path.join(self.project.code_root, path)), int(line or 1)

    def describe(self, rid):
        node = self.reqs.get(rid, {})
        out = ['**`%s`** · %s · %s' % (rid, node.get('status', '?'), node.get('title', ''))]
        text = self.plain.get(rid) or node.get('statement') or ''
        if text:
            out.append(text)
        for con in (node.get('contradiction') or [])[:3]:
            out.append('⛔ Contradiction: %s' % con[:400])
        triage = node.get('suspect_triage') or []
        for i, sus in enumerate((node.get('suspect') or [])[:3]):
            t = triage[i] if i < len(triage) else {}
            ticket = ' · [#%s](%s)' % (t.get('ticket') or '', t['url']) if t.get('url') else \
                ' · #%s' % t['ticket'] if t.get('ticket') else ''
            out.append('⚠️ Suspect: %s%s' % (sus[:400], ticket))
        if node.get('conformance') and node['conformance'] != 'up to date':
            out.append('_conformance: %s_' % node['conformance'])
        if node.get('proof_level'):         # review.proofs.009
            import proofs
            out.append('_proof: %s_' % proofs.says(node))
        return '\n\n'.join(out)


def build_server(project):
    from lsprotocol import types as t
    from pygls.lsp.server import LanguageServer

    server = LanguageServer('diloom', sl.__dict__.get('VERSION', '0.1.0'))
    index = SpecIndex(project)

    def text_of(uri):
        doc = server.workspace.get_text_document(uri)
        return doc.source

    def is_spec(path):
        return path.endswith('spec.md') and os.sep + 'openspec' + os.sep in path

    def is_journey(path):
        return path.endswith('.md') and os.sep + os.path.join('openspec', 'journeys') + os.sep in path

    def journey_diagnostics(uri):
        return [t.Diagnostic(range=t.Range(start=t.Position(line=n, character=a),
                                           end=t.Position(line=n, character=b)),
                             message=msg, source='diloom', severity=t.DiagnosticSeverity.Error)
                for n, a, b, msg in journey_problems(text_of(uri), index.reqs, index.caps, index.roles)]

    def code_diagnostics(uri, path):
        rel = index.rel(path)
        if rel is None:
            return []
        out = []
        for s in index.symbols(rel, text_of(uri)):
            for rid in index.requirements_of(s.key):
                for sus in (index.reqs.get(rid, {}).get('suspect') or []):
                    out.append(t.Diagnostic(
                        range=t.Range(start=t.Position(line=s.start - 1, character=0),
                                      end=t.Position(line=s.start - 1, character=200)),
                        message='%s: %s' % (rid, sus[:500]), source='diloom',
                        severity=t.DiagnosticSeverity.Information))
        return out

    def spec_diagnostics(path):
        import extract_specs
        out = []
        try:
            idx = extract_specs.anchor_index(project.code_root, [path])
            _reqs, errors, warnings = extract_specs.check_spec(project.code_root, path, idx)
        except Exception as exc:  # keep the server alive on a broken file
            errors, warnings = ['%s:1 %s' % (os.path.relpath(path, project.code_root), exc)], []
        for level, items in ((t.DiagnosticSeverity.Error, errors), (t.DiagnosticSeverity.Warning, warnings)):
            for item in items:
                m = LOC_RE.match(item)
                line = int(m.group('line')) - 1 if m else 0
                msg = m.group('msg') if m else item
                out.append(t.Diagnostic(range=t.Range(start=t.Position(line=line, character=0),
                                                      end=t.Position(line=line, character=200)),
                                        message=msg, source='diloom check', severity=level))
        return out

    warned = []

    def warn_missing():
        if index.missing and not warned:
            warned.append(True)
            server.window_show_message(t.ShowMessageParams(
                type=t.MessageType.Warning,
                message='diloom cannot read this language (%s). Reinstall with the matching extra, '
                        'e.g. `uv tool install "diloom[lsp,laravel,nextjs]"`.' % index.missing))

    def publish(uri):
        index.reload()
        path = uri_to_path(uri)
        diags = (spec_diagnostics(path) if is_spec(path) else journey_diagnostics(uri) if is_journey(path)
                 else code_diagnostics(uri, path))
        server.text_document_publish_diagnostics(t.PublishDiagnosticsParams(uri=uri, diagnostics=diags))
        warn_missing()

    @server.feature(t.TEXT_DOCUMENT_DID_OPEN)
    def did_open(ls, params):
        publish(params.text_document.uri)

    @server.feature(t.TEXT_DOCUMENT_DID_SAVE)
    def did_save(ls, params):
        publish(params.text_document.uri)

    @server.feature(t.TEXT_DOCUMENT_COMPLETION,
                    t.CompletionOptions(trigger_characters=['.', ' ', '[', ',']))
    def completion(ls, params):
        index.reload()
        if not is_journey(uri_to_path(params.text_document.uri)):
            return None
        kind, ids = journey_completions(text_of(params.text_document.uri), params.position.line,
                                        index.reqs, index.caps, index.roles)
        pool = {'role': index.roles, 'capability': index.caps, 'requirement': index.reqs}.get(kind, {})
        return t.CompletionList(is_incomplete=False, items=[
            t.CompletionItem(label=i, detail=(pool.get(i) or {}).get('title') or '',
                             kind=t.CompletionItemKind.Reference) for i in ids])

    @server.feature(t.TEXT_DOCUMENT_HOVER)
    def hover(ls, params):
        index.reload()
        path = uri_to_path(params.text_document.uri)
        if is_journey(path):
            line = text_of(params.text_document.uri).split('\n')[params.position.line]
            for m in JOURNEY_ID_RE.finditer(line):
                if m.start(1) <= params.position.character <= m.end(1) and m.group(1) in index.reqs:
                    return t.Hover(contents=t.MarkupContent(kind=t.MarkupKind.Markdown,
                                                            value=index.describe(m.group(1))))
            return None
        rel = index.rel(path)
        if rel is None or is_spec(path):
            return None
        sym = index.symbol_at(index.symbols(rel, text_of(params.text_document.uri)),
                              params.position.line + 1)
        if sym is None:
            return None
        ids = index.requirements_of(sym.key)
        if not ids:
            return None
        body = '\n\n---\n\n'.join(index.describe(r) for r in ids[:6])
        return t.Hover(contents=t.MarkupContent(kind=t.MarkupKind.Markdown,
                                                value='**diloom** · `%s`\n\n%s' % (sym.name, body)))

    @server.feature(t.TEXT_DOCUMENT_CODE_LENS)
    def code_lens(ls, params):
        index.reload()
        path = uri_to_path(params.text_document.uri)
        rel = index.rel(path)
        if rel is None or is_spec(path):
            return []
        lenses = []
        for s in index.symbols(rel, text_of(params.text_document.uri)):
            ids = index.requirements_of(s.key)
            if not ids or s.kind == 'class':
                continue
            first = index.reqs.get(ids[0], {})
            suspects = sum(len(index.reqs.get(r, {}).get('suspect') or []) for r in ids)
            title = 'diloom: %d requirement%s · %s%s' % (
                len(ids), '' if len(ids) == 1 else 's', (first.get('title') or ids[0])[:60],
                ' · ⚠️ %d suspect' % suspects if suspects else '')
            loc = index.spec_location(ids[0])
            cmd = t.Command(title=title, command='diloom.openRequirement',
                            arguments=[path_to_uri(loc[0]), loc[1]] if loc else [])
            lenses.append(t.CodeLens(range=t.Range(start=t.Position(line=s.start - 1, character=0),
                                                   end=t.Position(line=s.start - 1, character=0)),
                                     command=cmd))
        return lenses

    @server.feature(t.TEXT_DOCUMENT_REFERENCES)
    def references(ls, params):
        index.reload()
        path = uri_to_path(params.text_document.uri)
        rel = index.rel(path)
        if rel is None or is_spec(path):
            return []
        sym = index.symbol_at(index.symbols(rel, text_of(params.text_document.uri)),
                              params.position.line + 1)
        if sym is None:
            return []
        out = []
        for rid in index.requirements_of(sym.key):
            loc = index.spec_location(rid)
            if loc:
                out.append(t.Location(uri=path_to_uri(loc[0]),
                                      range=t.Range(start=t.Position(line=loc[1] - 1, character=0),
                                                    end=t.Position(line=loc[1] - 1, character=0))))
        return out

    @server.feature(t.TEXT_DOCUMENT_DEFINITION)
    def definition(ls, params):
        path = uri_to_path(params.text_document.uri)
        if not is_spec(path):
            return None
        line = text_of(params.text_document.uri).split('\n')[params.position.line]
        ref = None
        for m in ANCHOR_RE.finditer(line):
            if m.start() <= params.position.character <= m.end():
                ref = m.group(1)
        if not ref or '::' not in ref:
            return None
        unit = sl.spec_module(path)
        key = project.anchor_key(unit, ref)
        file_rel, _, name = key.partition('::')
        full = os.path.join(project.code_root, file_rel)
        if not os.path.exists(full):
            return None
        with open(full, encoding='utf-8', errors='replace') as fh:
            syms = sl.parse_source(file_rel, fh.read())
        target = next((s for s in syms if s.name == name or s.key == key), None)
        if target is None and name.endswith('.*'):
            target = next((s for s in syms if s.name.startswith(name[:-1])), None)
        line_no = (target.start - 1) if target else 0
        return t.Location(uri=path_to_uri(full), range=t.Range(start=t.Position(line=line_no, character=0),
                                                                end=t.Position(line=line_no, character=0)))

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('command', nargs='?', default='lsp')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--log', help='log file (debugging)')
    parser.add_argument('--check', action='store_true', help='say whether the server can start here, and leave')
    args = parser.parse_args(argv)
    try:
        import lsprotocol.types  # noqa: F401
        import pygls  # noqa: F401
    except ImportError as e:
        print('diloom lsp: the packages of the editor features are missing (%s): '
              'uv tool install "diloom[lsp]", or pip install "diloom[lsp]"' % e.name, file=sys.stderr)
        return 3
    if args.check:
        return 0
    if args.log:
        logging.basicConfig(filename=args.log, level=logging.DEBUG)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    build_server(project).start_io()
    return 0


if __name__ == '__main__':
    sys.exit(main())
