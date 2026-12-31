#!/usr/bin/env python3
"""diloom features: the features of each capability, and their regrouping.

    diloom features [<unit>...]                    each capability, its features and how many
                                                   requirements each holds; flagged when they
                                                   group nothing (one requirement each)
    diloom features [<unit>...] --regroup [--all] [--dry-run] [--commit]
                                                   a model names 2 to 8 features per flagged
                                                   capability (every one with --all), from the
                                                   titles and statements only; the id lines
                                                   are rewritten, every other byte kept

A feature is what a product owner recognises the product doing; the capability
groups features, a feature groups requirements. An extraction that names one
feature per requirement leaves nothing to steer by: regrouping renames the
features, never the requirements, their ids or their status.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lib as sl  # noqa: E402
import style  # noqa: E402

MAX_FEATURES = 8

SYSTEM_REGROUP = """You group the requirements of one capability of a product into features.
A feature names, in 1-4 words, what a product owner recognises the product doing
("Peer ranking", "Account sign-up"). Each feature groups several requirements that
are about the same thing. Give 2 to {max} features ({fewer} at most here), every
requirement in exactly one of them, spelled alike. Reuse a current feature name
when it fits. Never rename, merge or split the requirements themselves.
Answer in JSON: {{"features": {{"<requirement id>": "<feature>", ...}}}}."""


def capabilities(project, units=()):
    """[(spec.md path, cap id, requirements)] of the units given (all when none)."""
    import composition as cp
    out = []
    for path, _owner in cp.all_specs(project):
        reqs = [r for r in sl.parse_spec(path) if r['id']]
        if not reqs:
            continue
        unit, cap = reqs[0]['id'].split('.')[:2]
        if units and unit not in units:
            continue
        out.append((path, 'cap.%s.%s' % (unit, cap), reqs))
    return sorted(out, key=lambda c: c[1])


def summary(reqs):
    """[(feature, count)] in order of first appearance ('' for none)."""
    counts = {}
    for r in reqs:
        f = (r['feature'] or '').strip()
        counts[f] = counts.get(f, 0) + 1
    return list(counts.items())


def regroup_prompt(cap_id, reqs):
    lines = ['# %s' % cap_id, '']
    for r in reqs:
        lines.append('- `%s` · current feature: %s · %s: %s' % (
            r['id'], r['feature'] or '(none)', r['title'], r['statement']))
    return '\n'.join(lines)


def check_answer(reqs, answer):
    """{id: feature} from the model's answer, or ValueError saying what is wrong."""
    got = (answer or {}).get('features') if isinstance(answer, dict) else None
    if not isinstance(got, dict):
        raise ValueError('no "features" object in the answer')
    ids = [r['id'] for r in reqs]
    missing = [i for i in ids if not str(got.get(i) or '').strip()]
    if missing:
        raise ValueError('no feature for %s' % ', '.join(missing))
    mapping = {i: ' '.join(str(got[i]).split()) for i in ids}
    names = {v.lower() for v in mapping.values()}
    if len(names) > MAX_FEATURES or style.feature_problem(list(mapping.values())):
        raise ValueError('%d features for %d requirements: still not grouped' % (len(names), len(ids)))
    return mapping


def regroup(path, reqs, mapping):
    """Rewrite the feature of each requirement of the spec at `path`; True when changed."""
    import edit

    def change(text):
        for r in reqs:
            if (r['feature'] or '').strip() != mapping[r['id']]:
                text = edit.set_requirement(text, r['id'], feature=mapping[r['id']])
        return text
    return edit._rewrite(path, change)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='diloom features', description=__doc__.split('\n')[0])
    parser.add_argument('units', nargs='*', help='the units (default: all)')
    parser.add_argument('--repo', default='.', help='code root')
    parser.add_argument('--spec-root', help='folder holding openspec/ (default: the code root)')
    parser.add_argument('--regroup', action='store_true', help='a model names the features of flagged capabilities')
    parser.add_argument('--all', action='store_true', help='with --regroup: every capability, flagged or not')
    parser.add_argument('--dry-run', action='store_true', help='with --regroup: print, write nothing')
    parser.add_argument('--commit', action='store_true', help='with --regroup: commit the rewritten specs')
    parser.add_argument('--author', help='"Name <mail>" of the person (default: git config)')
    args = parser.parse_args(argv)
    project = sl.configure(os.path.abspath(args.repo), args.spec_root)
    caps = capabilities(project, set(args.units))
    if not caps:
        print('no capability%s' % (' in ' + ', '.join(args.units) if args.units else ''))
        return 1
    changed, failed = [], 0
    for path, cap_id, reqs in caps:
        problem = style.feature_problem([r['feature'] for r in reqs])
        if not args.regroup:
            print('%s · %d requirements · %d features%s' % (
                cap_id, len(reqs), len(summary(reqs)), ' · ' + problem if problem else ''))
            for feature, count in summary(reqs):
                print('    %3d  %s' % (count, feature or '(none)'))
            continue
        if not problem and not args.all:
            continue
        fewer = min(MAX_FEATURES, max(2, len(reqs) // 2))
        system = SYSTEM_REGROUP.format(max=MAX_FEATURES, fewer=fewer)
        try:
            mapping = check_answer(reqs, sl.ask_json(system, regroup_prompt(cap_id, reqs),
                                                     label='features %s' % cap_id))
        except (ValueError, sl.LLMUnavailable) as exc:
            print('%s: not regrouped: %s' % (cap_id, exc))
            failed += 1
            continue
        groups = {}
        for r in reqs:
            groups.setdefault(mapping[r['id']], []).append(r['id'].rsplit('.', 1)[1])
        print('%s · %d features for %d requirements' % (cap_id, len(groups), len(reqs)))
        for feature, nums in groups.items():
            print('    %-32s %s' % (feature, ' '.join(nums)))
        if args.dry_run or regroup(path, reqs, mapping):
            changed.append(path)
    if args.regroup and changed and args.commit and not args.dry_run:
        import gitops
        author = gitops.parse_author(args.author) if args.author else gitops.default_author(project.spec_root)
        print(gitops.commit(project.spec_root, changed,
                            'Features regrouped: 2 to %d per capability (%d capabilities)'
                            % (MAX_FEATURES, len(changed)), author, []))
    if args.regroup:
        print('%d capabilities regrouped%s, %d not' % (len(changed), ' (dry run: nothing written)'
                                                        if args.dry_run else '', failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
