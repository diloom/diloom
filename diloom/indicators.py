"""The indicators of a product: how far each of its objectives is met.

A product page lists them in its front matter, each tied to one objective by its
position in the Objectives section:

    indicators:
      - id: validated
        title: "Requirements validated"
        objective: 1
        measure: validated
        target: ">= 90"

A measure is computed from git (diloom computes it when it builds the graph),
from Diloom Cockpit (computed at each sync) or entered by hand in Diloom Cockpit
(a figure of the real use of the product, e.g. folders taken over per day).
"""
import collections
import json
import re

# measure -> (what it counts, unit, who computes it)
MEASURES = {
    'validated': ('requirements of the product validated, in %', '%', 'git'),
    'journeys_passed': ('journeys of the product whose last play passed, in %', '%', 'git'),
    'to_review': ('requirements whose validation is to review', '', 'git'),
    'proposed': ('requirements proposed, not built yet', '', 'git'),
    'suspect': ('requirements the code may no longer meet', '', 'git'),
    'stale': ('requirements whose recorded proof no longer holds for their code or wording', '', 'git'),
    'proved': ('requirements of the product with a proof that holds (tested, passed or played), in %', '%', 'git'),
    'review_days': ('days the oldest review of the owner has been waiting', 'days', 'odoo'),
    'manual': ('a figure of the real use of the product, entered in Diloom Cockpit', '', 'manual'),
}

_TARGET = re.compile(r'^\s*(>=|<=|>|<|=)\s*(-?\d+(?:\.\d+)?)\s*%?\s*$')
_ID = re.compile(r'^[a-z0-9][a-z0-9_-]*$')
KEYS = ('id', 'title', 'objective', 'measure', 'unit', 'target')


def parse_target(text):
    """'>= 90' -> ('>=', 90.0); ValueError when it is not one comparison."""
    m = _TARGET.match(str(text or ''))
    if not m:
        raise ValueError('target %r: a comparison and a number, e.g. ">= 90" or "<= 3"' % (text,))
    return m.group(1), float(m.group(2))


def met(value, target):
    """Whether `value` reaches `target`; None when there is no value yet."""
    if value is None:
        return None
    op, number = parse_target(target)
    return {'>=': value >= number, '<=': value <= number, '>': value > number,
            '<': value < number, '=': value == number}[op]


def check(indicators, objectives):
    """The errors of the `indicators:` of a product with `objectives` objectives."""
    if indicators in (None, []):
        return []
    if not isinstance(indicators, list):
        return ['indicators: a list of {id, title, objective, measure, target}']
    errors, seen = [], set()
    for n, ind in enumerate(indicators, 1):
        if not isinstance(ind, dict):
            errors.append('indicator %d: {id, title, objective, measure, target}' % n)
            continue
        iid = str(ind.get('id') or '')
        name = iid or 'indicator %d' % n
        if not _ID.match(iid):
            errors.append('%s: an id in lowercase letters, digits and dashes' % name)
        elif iid in seen:
            errors.append('%s: two indicators with this id' % name)
        seen.add(iid)
        if not str(ind.get('title') or '').strip():
            errors.append('%s: a title says what is measured' % name)
        if ind.get('measure') not in MEASURES:
            errors.append('%s: measure %r is not one of %s' % (name, ind.get('measure'), ', '.join(MEASURES)))
        obj = ind.get('objective')
        if not isinstance(obj, int) or isinstance(obj, bool) or not 1 <= obj <= objectives:
            errors.append('%s: objective %r is not the number of one of the %d objectives'
                          % (name, obj, objectives))
        try:
            parse_target(ind.get('target'))
        except ValueError as exc:
            errors.append('%s: %s' % (name, exc))
        unknown = sorted(set(ind) - set(KEYS))
        if unknown:
            errors.append('%s: unknown key %s (keys: %s)' % (name, ', '.join(unknown), ', '.join(KEYS)))
    return errors


def unmeasured(indicators, objectives):
    """The numbers of the objectives that no indicator measures."""
    covered = {ind.get('objective') for ind in indicators or [] if isinstance(ind, dict)}
    return [n for n in range(1, objectives + 1) if n not in covered]


def measure(kind, requirements, journeys):
    """The value of a measure computed from git, or None.

    `requirements`: the requirement nodes of the product, each with its
    `validation` for this product ('validated', 'rejected', 'to_review' or None);
    `journeys`: the journey nodes of the product. A product with no requirement
    (or no journey, for journeys_passed) has no value: unmeasured, not 0."""
    if kind == 'validated':
        if not requirements:
            return None
        done = sum(1 for r in requirements if r.get('_validation') == 'validated')
        return round(100.0 * done / len(requirements), 1)
    if kind == 'journeys_passed':
        if not journeys:
            return None
        # a journey played on other code no longer counts (review.proofs.002)
        passed = sum(1 for j in journeys if (j.get('played') or {}).get('result') == 'passed'
                     and j.get('played_on') != 'other code')
        return round(100.0 * passed / len(journeys), 1)
    if not requirements:        # a count over no requirement is not measured, not 0
        return None
    if kind == 'to_review':
        return float(sum(1 for r in requirements if r.get('_validation') == 'to_review'))
    if kind == 'proposed':
        return float(sum(1 for r in requirements if r.get('status') == 'proposed'))
    if kind == 'suspect':
        return float(sum(1 for r in requirements if r.get('suspect')))
    if kind == 'proved':
        if not requirements:
            return None
        import proofs
        done = sum(1 for r in requirements if proofs.at_least(r, proofs.PROVED))
        return round(100.0 * done / len(requirements), 1)
    if kind == 'stale':
        return float(sum(1 for r in requirements if (r.get('proof') or {}).get('state') == 'stale'))
    return None


def compute(g, reqs_of):
    """Give each indicator of each product node of the graph `g` its unit,
    who computes it, and, for a measure of git, its value and whether its
    target is met; warn on missed targets and unmeasured objectives.
    `reqs_of`: product id -> its requirement ids."""
    nodes = g.nodes
    for pid, node in nodes.items():
        if node['type'] != 'product':
            continue
        objectives = node.get('objectives') or []
        inds = node.get('indicators') or []
        errors = check(inds, len(objectives))
        if errors:
            g.errors.extend('%s: %s' % (node['source'], e) for e in errors)
            continue
        missing = unmeasured(inds, len(objectives))
        if objectives and missing:
            g.warnings.append('%s: objective %s measured by no indicator' % (
                pid, ', '.join(str(n) for n in missing)))
        reqs = []
        for rid in sorted(reqs_of.get(pid, ())):
            r = nodes.get(rid)
            if r:
                reqs.append(dict(r, _validation=(r.get('validation') or {}).get(pid)))
        journeys = [n for n in nodes.values() if n['type'] == 'journey' and n.get('product') == pid]
        if reqs:                # how strongly its requirements are proved (review.proofs.008)
            import proofs
            levels = collections.Counter(r.get('proof_level') or 'none' for r in reqs)
            node['proof_levels'] = {lv: levels[lv] for lv in proofs.LEVELS}
        out = []
        for ind in inds:
            label, unit, by = MEASURES[ind['measure']]
            item = {k: ind[k] for k in KEYS if k in ind}
            item['target'] = str(ind['target']).strip()
            item.setdefault('unit', unit)
            item['computed_by'] = by
            if by == 'git':
                value = measure(ind['measure'], reqs, journeys)
                item['value'] = value
                item['met'] = met(value, item['target'])
                if item['met'] is False:
                    g.warnings.append('%s: %s is %s, target %s' % (
                        pid, ind['title'], _show(value, item['unit']), item['target']))
            out.append(item)
        if out:
            node['indicators'] = out


def _show(value, unit):
    text = ('%g' % value) if value is not None else '-'
    return text + (unit if unit == '%' else (' ' + unit if unit else ''))


def to_yaml(indicators):
    """The `indicators:` block of a product's front matter, one key per line."""
    if not indicators:
        return ['indicators: []']
    lines = ['indicators:']
    for ind in indicators:
        first = True
        for key in KEYS:
            if key not in ind or ind[key] in (None, ''):
                continue
            value = ind[key]
            if key == 'objective':
                text = str(int(value))
            elif key in ('id', 'measure'):
                text = str(value)
            else:
                text = json.dumps(str(value), ensure_ascii=False)
            lines.append('%s%s: %s' % ('  - ' if first else '    ', key, text))
            first = False
    return lines
