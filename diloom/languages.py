#!/usr/bin/env python3
"""diloom languages: the languages whose functions diloom reads with parsers it did not write.

    diloom languages              which ones, and what is ready on this machine
    diloom languages --get go java   (or `all`) download their grammars, once

An optional module: tree-sitter-language-pack gives the grammars and, for each language, the query
that finds its functions (`tags.scm`). Nothing here knows the syntax of a language; what a route or a
guard is in its frameworks is not read. `diloom diff --work` uses it (review.work.008). Everything
that touches the pack is in this file: its interface changes between versions, so the version is fixed
in pyproject.toml. Its parsers are downloaded by the command above, never while code is read.
"""
import argparse
import functools
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import spec_lib as sl           # noqa: E402

# Only those whose query gives the whole function: for C, C++ or Dart it gives the signature alone, and
# a change in the body would not be seen.
LANGUAGES = {'go': ('Go', ('.go',)), 'java': ('Java', ('.java',)), 'ruby': ('Ruby', ('.rb',)), 'csharp': ('C#', ('.cs',)),
             'rust': ('Rust', ('.rs',)), 'kotlin': ('Kotlin', ('.kt', '.kts')), 'scala': ('Scala', ('.scala',)),
             'swift': ('Swift', ('.swift',)), 'elixir': ('Elixir', ('.ex', '.exs')), 'lua': ('Lua', ('.lua',)),
             'r': ('R', ('.r', '.R')), 'solidity': ('Solidity', ('.sol',))}
EXTENSIONS = {ext: name for name, (_title, exts) in LANGUAGES.items() for ext in exts}
INSTALL = 'pip install "diloom[languages]"'
CONTAINERS = {'definition.' + k for k in ('class', 'module', 'interface', 'struct', 'type', 'enum', 'trait', 'object')}
FUNCTIONS = {'definition.function', 'definition.method'}
TEST_PATH = re.compile(r'(?:^|/)(?:tests?|specs?|androidTest|[\w.]*Tests?)/|_(?:test|spec)\.\w+$|(?:^|/)test[_-][^/]*$'
                       r'|(?:^|[/\w])(?:Tests?|Spec|IT)\.(?:java|kts?|scala|cs|swift|sol)$|\.t\.sol$')
TEST_NAME = re.compile(r'(?:[Tt]est|Benchmark|Fuzz|Example)(?![a-z])')
# @Test, [Fact], #[tokio::test]: written on the function, whatever its name
TEST_MARK = re.compile(r'(?:@|\[)\s*(?:\w+(?:::|\.))*(?:\w*Test|TestMethod|TestCase|Fact|Theory|test)\b')


def of(path):
    """The language of a file read here, or None."""
    return EXTENSIONS.get(os.path.splitext(path)[1])


def is_test(path):
    return bool(TEST_PATH.search(path))


def _pack():
    try:
        import tree_sitter_language_pack as pack
        from tree_sitter import QueryCursor     # noqa: F401  (tree-sitter 0.25)
    except ImportError:
        return None
    return pack


def installed():
    return _pack() is not None


@functools.lru_cache(maxsize=None)
def _engine(name):
    """(parser, query) of a language, or None when its grammar is not on this machine."""
    pack = _pack()
    if not pack or name not in pack.downloaded_languages():     # get_language would download it
        return None
    from tree_sitter import Parser, Query
    language = pack.get_language(name)
    return Parser(language), Query(language, pack.get_tags_query(name))


def ready(name):
    return _engine(name) is not None


def globs():
    """What to give git to search the files of the languages ready here."""
    return ['*' + ext for ext, name in EXTENSIONS.items() if ready(name)]


def fix(name):
    """What to do for a language that is not read."""
    return ('' if installed() else INSTALL + ' && ') + 'diloom languages --get ' + name


def get(names):
    """Download the grammars of these languages."""
    _pack().download(list(names))
    _engine.cache_clear()


def _text(node):
    return node.text.decode('utf-8', 'replace')


@functools.lru_cache(maxsize=None)
def _query(name, text):
    from tree_sitter import Query
    return Query(_pack().get_language(name), text)


def captures(name, source, query):
    """{capture: nodes} of a query (the `.scm` language of tree-sitter) on a text; {} without the grammar."""
    if not ready(name):
        return {}
    from tree_sitter import QueryCursor
    return QueryCursor(_query(name, query)).captures(_engine(name)[0].parse(source.encode('utf-8', 'replace')).root_node)


def _definitions(name, source):
    """([(name node, function node)] in the order of the file, {node id: name} of what holds functions)."""
    from tree_sitter import QueryCursor
    parser, query = _engine(name)
    tree = parser.parse(source.encode('utf-8', 'replace'))
    held, holders = {}, {}
    for _pattern, found in QueryCursor(query).matches(tree.root_node):
        named = found.get('name')
        for kind, nodes in found.items():
            if not named:
                continue
            if kind in CONTAINERS:
                holders[nodes[0].id] = _text(named[0])
            elif kind in FUNCTIONS:     # said twice (Swift: the class, then the function): the smallest
                was = held.get(named[0].start_byte)
                if not was or nodes[0].end_byte - nodes[0].start_byte < was[1].end_byte - was[1].start_byte:
                    held[named[0].start_byte] = (named[0], nodes[0])
    return tree, [held[k] for k in sorted(held)], holders


def _owner(node, holders, functions):
    """The names a function is held by, outermost first; None for a function inside another."""
    out = []
    receiver = node.child_by_field_name('receiver')             # Go: func (s *Shop) Total()
    if receiver is not None:
        words = re.findall(r'\w+', re.sub(r'\[.*', '', _text(receiver)))
        out += words[-1:]
    above = node.parent
    while above is not None:
        if above.id in functions:
            return None
        if above.id in holders:
            out.append(holders[above.id])
        elif above.type == 'impl_item' and above.child_by_field_name('type') is not None:       # Rust
            out += re.findall(r'\w+', _text(above.child_by_field_name('type')))[:1]
        above = above.parent
    return out[::-1]


def _norm(node, data):
    """The words of a function, without its comments nor its layout."""
    out, todo, at = [], [node], node.start_byte

    def between(end):
        gap = data[at:end].strip()      # what a grammar leaves to no node: the text of some strings
        if gap:
            out.append(gap)

    while todo:
        n = todo.pop()
        comment = 'comment' in n.type
        if n.children and not comment:
            todo += reversed(n.children)
            continue
        between(n.start_byte)
        if not comment:
            out.append(data[n.start_byte:n.end_byte].strip())
        at = max(at, n.end_byte)
    between(node.end_byte)
    return b' '.join(w for w in out if w).decode('utf-8', 'replace')


def _marked(name, node):
    """Whether a function is said to be a test where it is written."""
    before, above = [_text(node)[:max(name.start_byte - node.start_byte, 0)]], node.prev_named_sibling
    while above is not None and re.search(r'attribute|annotation', above.type):
        before.append(_text(above))
        above = above.prev_named_sibling
    return any(TEST_MARK.search(b) for b in before)


def parse(path, source):
    """The functions of a file as symbols; [] when its language is not ready. A file of tests without a
    function that is one (RSpec, ExUnit) is one test, named after the file."""
    language = of(path)
    if not language or not source or not ready(language):
        return []
    tree, found, holders = _definitions(language, source)
    data, tests, functions, out = source.encode('utf-8', 'replace'), is_test(path), {n.id for _name, n in found}, []
    for name, node in found:
        owner = _owner(node, holders, functions)
        if owner is None:
            continue
        said = _text(name)
        kind = 'test' if _marked(name, node) or tests and TEST_NAME.match(said) else 'method' if owner else 'function'
        whole = '.'.join(owner + [said])
        out.append(sl.Symbol('%s::%s' % (path, whole), path, whole, kind, node.start_point[0] + 1, node.end_point[0] + 1,
                             {}, _norm(node, data)))
    if tests and re.search(r'_(?:test|spec)\.', path) and not any(s.kind == 'test' for s in out):
        stem = os.path.splitext(os.path.basename(path))[0]
        out.append(sl.Symbol('%s::%s' % (path, stem), path, stem, 'test', 1, source.count('\n') + 1, {},
                             _norm(tree.root_node, data)))
    return out


def names(path, source):
    """The names of the functions of a file, without their owners."""
    language = of(path)
    return [_text(name) for name, _node in _definitions(language, source)[1]] if source and language and ready(language) else []


def by_name(symbols, others):
    """{name: symbol}, the functions of one name in a file (overloads) as one: its words are those of all
    of them, its place that of the first that `others` does not have."""
    out, known = {}, {(s.name, s.norm) for s in others}
    for s in symbols:
        out.setdefault(s.name, []).append(s)
    for name, those in out.items():
        first = next((s for s in those if (s.name, s.norm) not in known), those[0])
        out[name] = first if len(those) == 1 else sl.Symbol(
            first.key, first.path, name, first.kind, first.start, first.end, first.info, '\n'.join(s.norm for s in those))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom languages', description=__doc__.split('\n')[0])
    parser.add_argument('--get', nargs='+', metavar='LANGUAGE', help='download the grammars of these languages (`all`), once')
    args = parser.parse_args(argv)
    if args.get:
        names = list(LANGUAGES) if args.get == ['all'] else [n.lower() for n in args.get]
        unknown = [n for n in names if n not in LANGUAGES]
        if unknown:
            print('not read: %s (one of: %s)' % (', '.join(unknown), ', '.join(LANGUAGES)), file=sys.stderr)
            return 2
        if not installed():
            print('first: ' + INSTALL, file=sys.stderr)
            return 1
        try:
            get(names)
        except Exception as exc:        # no network, a refused checksum: said, not a crash
            print('not downloaded: %s' % exc, file=sys.stderr)
            return 1
    for name, (title, exts) in LANGUAGES.items():
        print('%-9s %-9s %-12s %s' % (name, title, ' '.join(exts), 'ready' if ready(name) else fix(name)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
