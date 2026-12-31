"""`diloom <command>`: one entry point for every tool.

    diloom diff [BASE[..HEAD]]   what a change does in behaviours: routes, guards, declared
                       rules; in any repository, no specs, no configuration, no model
    diloom story       a product told release by release, on one HTML page (git tags)
    diloom init        scaffold openspec/ for a code base (profile, units, roles, product, CI)
    diloom estimate    size of each unit and expected tokens before extracting
    diloom product     list products, create one, move units between products
    diloom journeys    journeys by product; new one; draft the missing ones with a model
    diloom roles       roles of roles.yml; describe the TODO ones with a model
    diloom domains     the assistant proposes the domains of a product; accept them
    diloom validate    business validation of requirements, product by product
    diloom suspects [--json] | suspects triage <requirement>   the suspects and their triage
    diloom history <id>   who changed a requirement, journey, role... and when (git)
    diloom edit requirement|journey|product   change one field, every other byte kept (--commit)
    diloom add requirement <capability>   a proposed requirement, before its code (--commit)
    diloom add journey <product> --role R --title T | add product --title T [--units ...]
    diloom remove requirement|journey|product <id>   the graph kept valid (--commit)
    diloom features [<unit>...] [--regroup]   the features of each capability; a model
                       groups them, 2 to 8 per capability, when each holds one requirement
    diloom prove [<unit>...]   link each requirement to the tests already written that check
                       its rule (a model picks among the tests calling its code)
    diloom proofs print|stamp|list   what each proof checked (code and wording fingerprints):
                       a test run recorded, journeys played on other code, stale proofs
    diloom stated [<unit>...]   where the code writes each requirement's rule (a fragment the
                       graph checks), or that it is inferred
    diloom composition    what each product is made of: modules, sources (submodules), variants
    diloom fold <unit> <capability> [--into CAP]   a capability written for one file
                       into the one of its feature, former ids kept as replaced
    diloom split       cut an Odoo addon too big for one pass into parts (config.yaml units)
    diloom lsp         language server for editors (VS Code, JetBrains, Neovim...)
    diloom mcp         the specs served read-only to any agent (Model Context Protocol, stdio)
    diloom tools|update  supported assistants / refresh installed skills
    diloom doctor      whether the project is ready: Python, specs, profile, skills, MCP,
                       model, graph (changes nothing; --json)
    diloom languages [--get go java | all]   the other languages whose functions
                       `diff --work` reads, with optional parsers downloaded once
    diloom next        delegated requests waiting for the coding assistant
    diloom precommit|prepush   spec checks before a commit / a push (hooks install)
    diloom bundle <unit>     one self-contained model request per capability
    diloom entries|skeleton <unit>   deterministic entry-point sheets / draft requirements
    diloom declared <unit>|--all     rules the code declares (access, constraints, schedules,
                                     state changes), read without a model
    diloom facts|prompt|draft|check|nodes|report|review-sheet|score <unit>
    diloom graph       build and validate openspec/graph.json
    diloom render      docs/ views and the HTML site
    diloom query       impact, untested, orphans, journeys, levels, show
    diloom drift       drift check of a branch
    diloom connectors [--check]   the tools plugged in: tracker, code host, documentation
    diloom agent queue|run|status|submit|discard|watch   the local agent builds tickets
    diloom agent review|findings <product>   the local agent reviews the specs of a product
    diloom agent release <version> [--date]   the entries of Unreleased under that version
    diloom ticket open|read|close   tickets of builds on the tracker (JSON answers)
    diloom change open|read   a change request on the code host (JSON answers)
    diloom publish     the specs as Confluence pages, read-only; import-page: rules as proposals
    diloom link [--accept]   the specs of OpenSpec linked to the code, their files left as they are
    diloom import openspec <source> --unit U [--write] [--move]   OpenSpec specs taken in as
                       capabilities of a unit, each requirement proposed with an id

Common options (--repo for the code, --spec-root for the folder holding openspec/)
are passed through to the tool.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    # The tools import each other as top-level modules (spec_lib, forge...).
    sys.path.insert(0, HERE)

EXTRACT = {'facts', 'prompt', 'draft', 'check', 'nodes', 'report',
           'review-sheet', 'score'}
TOOLS = {'bundle': 'pipeline', 'init': 'init_project', 'estimate': 'estimate', 'split': 'split_odoo', 'product': 'products', 'journeys': 'journeys', 'roles': 'roles', 'domains': 'summary', 'validate': 'validations', 'suspects': 'review', 'history': 'gitops', 'edit': 'edit', 'composition': 'composition', 'graph': 'build_graph', 'declared': 'declared', 'features': 'features', 'prove': 'prove', 'doctor': 'doctor', 'diff': 'behaviour', 'story': 'story', 'import': 'import_specs', 'link': 'links', 'proofs': 'proofs', 'stated': 'stated',
         'render': 'render_views', 'query': 'graph_query', 'drift': 'spec_drift', 'languages': 'languages'}


def version():
    """The version installed; a checkout run from its sources has none."""
    from importlib import metadata
    try:
        return metadata.version('diloom')
    except metadata.PackageNotFoundError:
        return '(run from its sources, %s)' % os.path.dirname(HERE)


def nearest(command):
    """The command meant by a word that is none."""
    import difflib
    import re
    known = sorted(set(re.findall(r'[a-z][a-z-]+', ' '.join(re.findall(r'^ {4}diloom (\S+)', __doc__, re.M)))))
    return difflib.get_close_matches(command, known, 1)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0
    command, rest = argv[0], argv[1:]
    if command in ('--version', '-V', 'version'):
        print('diloom %s' % version())
        return 0
    if command in EXTRACT:
        import extract_specs
        # extract_specs takes its global options before the subcommand.
        globals_, local = [], []
        it = iter(rest)
        for arg in it:
            if arg in ('--repo', '--spec-root'):
                globals_ += [arg, next(it)]
            elif arg.startswith(('--repo=', '--spec-root=')):
                globals_.append(arg)
            else:
                local.append(arg)
        return extract_specs.main(globals_ + [command] + local)
    if command == 'lsp':
        import lsp
        return lsp.main(rest)
    if command == 'mcp':
        import mcp_server
        return mcp_server.main(rest)
    if command in ('tools', 'update'):
        import assistants
        return assistants.main([command] + rest)
    if command == 'next':
        import delegate
        return delegate.main([command] + rest)
    if command in ('precommit', 'prepush', 'hooks'):
        import hooks
        return hooks.main([command] + rest)
    if command in ('entries', 'skeleton'):
        import entries
        return entries.main([command] + rest)
    if command == 'agent':
        import agent
        return agent.main(rest)
    if command in ('connectors', 'ticket', 'change'):
        import connectors
        return connectors.main([command] + rest)
    if command in ('publish', 'import-page'):
        import docs_publish
        return docs_publish.main([command] + rest)
    if command == 'add':
        import edit
        return edit.main_add(rest)
    if command == 'remove':
        import edit
        return edit.main_remove(rest)
    if command == 'fold':
        import django_profile
        return django_profile.main_fold(rest)
    if command in TOOLS:
        module = __import__(TOOLS[command])
        return module.main(rest)
    near = nearest(command)
    print('diloom: no command %r.%s `diloom help` lists them.' % (command, ' Did you mean `diloom %s`?' % near[0] if near else ''), file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
