"""How a requirement is written: the rules given to whoever writes one (a model
extracting specs, an assistant or a person writing them forward), and the
checks that flag a statement drifting from them.

A requirement is one observable rule. Its statement says what a user, an API
client or another unit can see, never how the code does it; the why goes in the
capability's Purpose, the how in its design notes or the code.
"""
import re

MAX_WORDS = 40

RULES = """How to write a requirement:
- One observable rule: "[When/While/If <condition>,] the system SHALL <response>."
  One SHALL (with its SHALL NOT, if any), at most 40 words, no parentheses.
- The title states the rule in 3-8 words, as a sentence ("A rejection says why"),
  not a topic ("Rejections").
- Only what a user, an API client or another unit observes. Never name commands,
  classes, methods, fields, files, tables, transactions, locks, widgets, menus or
  screen positions: they belong to the Code anchors or to the design notes.
- No "so that", no "for instance": the why goes in the Purpose of the capability.
- Two outcomes joined by "and" are two requirements.
- Scenarios are declarative, one behaviour each: GIVEN a state, WHEN one event,
  THEN one observable outcome (AND for more of the same outcome). One scenario per
  outcome: the main case, then each refusal that matters. No clicks, no field names.
- Examples use one generic cast (a product owner, an administrator, a customer),
  never a client's names.
- A fixed bug or a new edge case adds a scenario or a requirement; it never
  lengthens a statement.
- The feature, after the status on the id line, names in 1-4 words what a product
  owner recognises the product doing ("Peer ranking", "Account sign-up"). A feature
  groups several requirements: a capability has 2 to 8 features, never one per
  requirement. Requirements about the same thing share one feature, spelled alike."""

_SHALL = re.compile(r'\b(SHALL|MUST|DOIT)\b(?!\s+NOT\b)')
_WHY = re.compile(r'\b(so that|in order to|for instance|e\.g\.|afin que|par exemple)\b', re.I)


MIN_SHARED = 6


def feature_problem(features):
    """What is wrong with the features of one capability's requirements (one
    name per requirement, '' for none), or None. From MIN_SHARED requirements,
    a capability whose features nearly all hold a single requirement groups
    nothing a product owner can steer by."""
    named = [f.strip().lower() for f in features if f and f.strip()]
    if len(features) < MIN_SHARED or not named:
        return None
    counts = {}
    for f in named:
        counts[f] = counts.get(f, 0) + 1
    if len(counts) * 4 > len(features) * 3:
        return ('%d features for %d requirements: a feature groups several requirements '
                '(2 to 8 per capability)' % (len(counts), len(features)))
    return None


def statement_of(text):
    """The statement of a requirement block: the paragraph(s) after its id line,
    before its anchor lines and scenarios."""
    lines = text.splitlines()
    out, started = [], False
    for line in lines[1:]:
        s = line.strip()
        if not started:
            if s.startswith('`') and '·' in s:     # the id line
                started = True
            continue
        if s.startswith(('- ', '#### ', '### ')):
            break
        out.append(s)
    return ' '.join(x for x in out if x)


def problems(statement):
    """What makes a statement drift from the rules, in a few words each."""
    out = []
    words = len(statement.split())
    if words > MAX_WORDS:
        out.append('%d words (at most %d: one rule, without how or why)' % (words, MAX_WORDS))
    shall = len(_SHALL.findall(statement))
    if shall > 1:
        out.append('%d SHALL: one rule per requirement' % shall)
    if '(' in statement:
        out.append('parentheses: an aside is a design note or another requirement')
    m = _WHY.search(statement)
    if m:
        out.append('"%s": the why goes in the Purpose' % m.group(0))
    return out
