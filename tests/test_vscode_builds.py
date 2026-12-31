"""The Builds view of the VS Code extension: the line of a run and its report, read from
editors/vscode/src/runs.ts with node (which strips the types), and the menus of package.json."""
import json
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
VSCODE = os.path.join(ROOT, 'editors', 'vscode')
NODE = shutil.which('node')

RUN = {'ref': '12', 'title': '[Shop] Delivery date', 'url': 'https://gitlab.example.com/team/shop/-/issues/12',
       'tracker': 'gitlab', 'state': 'ready', 'branch': 'build/12-shop-delivery-date', 'base': 'main',
       'base_sha': 'abc', 'worktree': '/tmp/w/12', 'reason': '', 'commits': ['a1b2c3 Delivery date'],
       'files': ['shop/orders.py', 'tests/test_delivery.py'], 'summary': 'delivery_date in shop/orders.py.',
       'product': 'The order shows its delivery date.', 'question': '', 'change_url': '', 'started': '', 'ended': ''}


def read(*parts):
    with open(os.path.join(VSCODE, *parts), encoding='utf8') as fh:
        return fh.read()


def runs(expr, **values):
    """The value of `expr`, a JS expression over the exports of runs.ts and `values`."""
    script = 'import * as runs from %s;\n%s\nprocess.stdout.write(JSON.stringify(%s));' % (
        json.dumps('file://' + os.path.join(VSCODE, 'src', 'runs.ts')),
        ''.join('const %s = %s;\n' % (k, json.dumps(v)) for k, v in values.items()), expr)
    out = subprocess.run([NODE, '--experimental-strip-types', '--no-warnings', '--input-type=module', '-e', script],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


TICKET = {'ref': '14', 'title': '[Shop] Gift wrapping', 'url': 'https://gitlab.example.com/team/shop/-/issues/14',
          'requirements': ['shop.orders.004'], 'product': 'product.shop'}


@unittest.skipUnless(NODE, 'node is not installed')
class ViewListsTheTicketsWaitingAndTheRuns(unittest.TestCase):
    """vscode.builds.001"""

    def test_one_waiting_one_ready(self):
        listing = {'tickets': [TICKET], 'runs': [RUN]}
        lines = runs('runs.projectLines(l)', l=listing)
        self.assertEqual(lines, [{'kind': 'group', 'group': 'waiting', 'count': 1},
                                 {'kind': 'group', 'group': 'runs', 'count': 1}])
        self.assertEqual(runs('[runs.groupLine("waiting", 1), runs.groupLine("runs", 1)]'),
                         [{'label': 'Waiting', 'description': '1'}, {'label': 'Runs', 'description': '1'}])
        line = runs('runs.runLine(r)', r=RUN)
        self.assertEqual(line['description'], 'ready for review · 2 files')
        self.assertEqual(line['context'], 'build-run-ready')
        builds = read('src', 'builds.ts')
        # each group lists its own: the tickets under Waiting, the runs under Runs
        self.assertIn("return item.group === 'waiting'\n        ? got.tickets.map(", builds)
        self.assertIn(': got.runs.map(', builds)
        self.assertIn('return projectLines(await this.listing(p))', builds)
        self.assertIn('const g = groupLine(item.group, item.count);', builds)
        # refreshed when a run changes: started, ended, submitted or discarded
        self.assertIn('setTimeout(() => this.refresh(), 1500);', builds)
        self.assertEqual(builds.count('this.refresh();'), 3)
        self.assertIn('refresh() { this.cache.clear(); this.changed.fire(undefined); }', builds)
        # per spec project: one node per project when there are several
        self.assertIn("projects.map(project => ({ kind: 'project', project }) as BuildItem)", builds)
        empty = runs('runs.projectLines(l)', l={'tickets': [], 'runs': []})
        self.assertEqual([runs('runs.groupLine(g, n).description', g=x['group'], n=x['count']) for x in empty],
                         ['no ticket waits', 'none'])

    def test_no_tracker(self):
        error = 'this project has no tracker: no ticket waits for a build'
        self.assertIn(error, read('..', '..', 'diloom', 'agent.py'), 'what diloom agent queue answers')
        lines = runs('runs.projectLines(l)', l={'tickets': [], 'runs': [], 'error': error})
        self.assertEqual(lines, [{'kind': 'message', 'text': runs('runs.NO_TRACKER')}])
        self.assertIn('No ticket tracker connected', lines[0]['text'])
        self.assertIn('connectors: in openspec/config.yaml', runs('runs.PLUG_ONE'), 'how to plug one')
        lines = runs('runs.projectLines(l)', l={'tickets': [], 'runs': [RUN], 'error': error})
        self.assertEqual([x['kind'] for x in lines], ['message', 'group'], 'runs already made still listed')
        lines = runs('runs.projectLines(l)', l={'tickets': [], 'runs': [], 'error': 'GitLab answered 401'})
        self.assertEqual(lines, [{'kind': 'message', 'text': 'GitLab answered 401'}], 'another error as it is')


@unittest.skipUnless(NODE, 'node is not installed')
class SubmittedRunShowsItsChangeRequest(unittest.TestCase):
    """vscode.builds.007"""

    def test_submitted_on_gitlab(self):
        url = 'https://gitlab.example.com/team/shop/-/merge_requests/9'
        line = runs('runs.runLine(r)', r=dict(RUN, state='submitted', change_url=url))
        # the reference first: a narrow side bar cuts the end of the description
        self.assertEqual(line['description'], '!9 · submitted')
        self.assertEqual(line['open'], url)
        self.assertEqual(line['context'], 'build-run-submitted')
        menus = json.loads(read('package.json'))['contributes']['menus']['view/item/context']
        self.assertTrue(any(m['command'] == 'diloom.builds.openChange' and 'build-run-submitted' in m['when']
                            and m['group'].startswith('inline') for m in menus))

    def test_references_by_code_host(self):
        self.assertEqual(runs('urls.map(runs.changeRef)', urls=[
            'https://gitlab.example.com/team/shop/-/merge_requests/9',
            'https://github.com/team/shop/pull/9', 'https://gitea.example.com/team/shop/pulls/9',
            'https://bitbucket.org/team/shop/pull-requests/9',
            'https://gitlab.example.com/team/shop/-/merge_requests/9/', 'https://example.com/elsewhere', '']),
            ['!9', '#9', '#9', '#9', '!9', '', ''])

    def test_no_change_request_yet(self):
        line = runs('runs.runLine(r)', r=dict(RUN, state='submitted'))
        self.assertEqual((line['description'], line['open']), ('submitted', ''))
        line = runs('runs.runLine(r)', r=dict(RUN, change_url='https://github.com/team/shop/pull/9'))
        self.assertEqual((line['description'], line['open']), ('ready for review · 2 files', ''))


@unittest.skipUnless(NODE, 'node is not installed')
class ReportOfARunOpensReadOnly(unittest.TestCase):
    """vscode.builds.008"""

    def test_closing_the_report(self):
        report = runs('runs.runReport(r)', r=RUN)
        self.assertEqual(report['name'], '#12 [Shop] Delivery date')
        for part in ('State: ready for review', '## For the product owner', '## For the technical review',
                     '- a1b2c3 Delivery date', '- shop/orders.py'):
            self.assertIn(part, report['content'])
        # read-only: served by the diloom-run provider, never an untitled document to save
        source = read('src', 'builds.ts')
        self.assertIn("registerTextDocumentContentProvider('diloom-run', this.reports)", source)
        self.assertIn('openTextDocument(this.reports.show(r))', source)
        self.assertNotIn('openTextDocument({', source)

    def test_name_without_slash(self):
        self.assertEqual(runs('runs.runReport(r).name', r=dict(RUN, ref='SHOP-3', title='Buy/sell')), 'SHOP-3 Buy∕sell')


@unittest.skipUnless(NODE, 'node is not installed')
class ReportOfASubmittedRunNamesItsChangeRequest(unittest.TestCase):
    """vscode.builds.010"""

    def test_the_report_of_a_submitted_run(self):
        url = 'https://gitlab.example.com/team/shop/-/merge_requests/9'
        content = runs('runs.runReport(r).content', r=dict(RUN, state='submitted', change_url=url))
        self.assertIn('Change request: [!9](%s)' % url, content)
        self.assertNotIn('Change request', runs('runs.runReport(r).content', r=RUN), 'not submitted yet')


@unittest.skipUnless(NODE, 'node is not installed')
class ReportNamesTheSpecsChangeRequestToo(unittest.TestCase):
    """vscode.builds.011"""

    def test_two_change_requests(self):
        code = 'https://gitlab.example.com/team/shop/-/merge_requests/9'
        specs = 'https://gitlab.example.com/team/shop-specs/-/merge_requests/4'
        r = dict(RUN, state='submitted', change_url=code,
                 specs={'repo': '/src/shop-specs', 'worktree': '/tmp/w/specs/12', 'branch': 'build/12-shop-delivery-date',
                        'base': 'main', 'base_sha': 'def', 'change_url': specs})
        content = runs('runs.runReport(r).content', r=r)
        self.assertIn('Change request: [!9](%s) for the code, [!4](%s) for the specs' % (code, specs), content)
        r['specs'] = dict(r['specs'], change_url='')     # specs apart, unchanged: the code's alone, as before
        self.assertIn('Change request: [!9](%s)  \n' % code, runs('runs.runReport(r).content', r=r))


@unittest.skipUnless(NODE, 'node is not installed')
class LineOfARunOnSpecsApartNamesBothChangeRequests(unittest.TestCase):
    """vscode.builds.012"""

    def test_two_change_requests_on_the_line(self):
        code = 'https://gitlab.example.com/team/shop/-/merge_requests/9'
        specs = 'https://gitlab.example.com/team/shop-specs/-/merge_requests/4'
        r = dict(RUN, state='submitted', change_url=code,
                 specs={'repo': '/src/shop-specs', 'worktree': '/tmp/w/specs/12', 'branch': 'build/12-shop-delivery-date',
                        'base': 'main', 'base_sha': 'def', 'change_url': specs})
        line = runs('runs.runLine(r)', r=r)
        self.assertEqual(line['description'], '!9 !4 · submitted')
        self.assertEqual(line['changes'], [{'of': 'code', 'ref': '!9', 'url': code},
                                           {'of': 'specs', 'ref': '!4', 'url': specs}])
        self.assertEqual(line['open'], code, 'a click opens a change request, the action offering both')
        # the developer opens the specs one: picked from both, its url opened in the browser
        source = read('src', 'builds.ts')
        self.assertIn('const changes = item?.kind === \'run\' ? runLine(item.run).changes : [];', source)
        self.assertIn('showQuickPick(changes.map(', source)
        self.assertIn('openExternal(vscode.Uri.parse(picked.url))', source)
        r['specs'] = dict(r['specs'], change_url='')     # specs unchanged: the code's alone, as before
        line = runs('runs.runLine(r)', r=r)
        self.assertEqual((line['description'], len(line['changes'])), ('!9 · submitted', 1))
        self.assertEqual(runs('runs.runLine(r).changes', r=dict(RUN, specs=dict(r['specs'], change_url=specs))), [],
                         'not submitted: nothing to open')


@unittest.skipUnless(NODE, 'node is not installed')
class SpecChangesOpenAsDiffs(unittest.TestCase):
    """vscode.builds.009"""

    SPECS = {'repo': '/src/shop-specs', 'worktree': '/tmp/w/specs/12', 'branch': 'build/12-shop-delivery-date',
             'base': 'main', 'base_sha': 'def', 'change_url': ''}

    def test_a_spec_file_changed(self):
        r = dict(RUN, files=RUN['files'] + ['specs:openspec/specs/shop/spec.md'], specs=self.SPECS)
        self.assertEqual(runs('runs.diffSides(r, "specs:openspec/specs/shop/spec.md", "/src/shop")', r=r),
                         {'repo': '/src/shop-specs', 'file': 'openspec/specs/shop/spec.md', 'base': 'def',
                          'head': 'build/12-shop-delivery-date'}, 'the base of the specs and their worktree of the run')
        self.assertEqual(runs('runs.diffSides(r, "shop/orders.py", "/src/shop")', r=r),
                         {'repo': '/src/shop', 'file': 'shop/orders.py', 'base': 'abc',
                          'head': 'build/12-shop-delivery-date'}, 'a file of the code, as before')
        source = read('src', 'builds.ts')     # the review opens the picked file through these sides
        self.assertIn('const d = diffSides(r, file, p.codeRoot);', source)
        self.assertIn("executeCommand('vscode.diff', side(d.base), side(d.head)", source)


@unittest.skipUnless(NODE, 'node is not installed')
class RunWhoseCodeWasClosed(unittest.TestCase):
    """agent.local.043: the Builds view shows what the queue says of a run waiting for its specs."""

    def test_the_code_closed_seen_by_the_developer(self):
        url = 'https://gitlab.example.com/team/shop/-/merge_requests/9'
        run = dict(RUN, state='submitted', change_url=url)
        review = [{'ref': '12', 'waiting': 'specs', 'change_url': url, 'code_closed': True,
                   'specs_change_url': 'https://gitlab.example.com/team/shop-specs/-/merge_requests/3'}]
        line = runs('runs.runLine(runs.withReview([r], review)[0])', r=run, review=review)
        self.assertEqual(line['description'], '!9 · code closed without merge, its specs still open')
        self.assertEqual(line['open'], url)
        review[0]['code_closed'] = False
        line = runs('runs.runLine(runs.withReview([r], review)[0])', r=run, review=review)
        self.assertEqual(line['description'], '!9 · submitted', 'its code open: no word of it')
        self.assertIn('runs: withReview(status.runs, review)', read('src', 'builds.ts'))



@unittest.skipUnless(NODE, 'node is not installed')
class RunHeldByItsBaseSaysSoOnItsLine(unittest.TestCase):
    """vscode.builds.013"""

    def test_held_by_its_base(self):
        reason = 'not submitted: its base main conflicts with it on 1 file(s): shop/orders.py'
        line = runs('runs.runLine(r)', r=dict(RUN, reason=reason, held_by_base=['shop/orders.py']))
        self.assertEqual(line['description'], 'waits for a merge of its base main')
        self.assertIn('Waits for a merge of its base `main`', line['tooltip'])
        self.assertIn('- shop/orders.py', line['tooltip'])
        self.assertEqual(line['context'], 'build-run-ready', 'still a ready run: reviewed and submitted as one')
        line = runs('runs.runLine(r)', r=RUN)
        self.assertEqual(line['description'], 'ready for review · 2 files', 'not held: as before')
        self.assertNotIn('Waits for a merge', line['tooltip'])
        self.assertIn('t.tooltip = new vscode.MarkdownString(line.tooltip);', read('src', 'builds.ts'))


def shown(when, item):
    """Whether a menu of the Builds view, by its `when`, shows on a line of context `item`."""
    m = re.search(r'viewItem (==|=~) (\S+)', when)
    if not m or 'view == diloom.builds' not in when:
        return False
    return m.group(2) == item if m.group(1) == '==' else bool(re.search(m.group(2).strip('/'), item))


@unittest.skipUnless(NODE, 'node is not installed')
class HeldRunMergesItsBaseFromItsLine(unittest.TestCase):
    """vscode.builds.014: the agent's part, the base merged in the worktree with real git, is
    tests/test_agent.py::TestAgent.test_resolving_the_conflict."""

    def test_resolving_the_conflict(self):
        held = dict(RUN, reason='not submitted: its base main conflicts with it on 1 file(s): shop/orders.py',
                    held_by_base=['shop/orders.py'])
        builds = read('src', 'builds.ts')
        self.assertIn("t.contextValue = r.state === 'ready' && r.held_by_base?.length ? `${line.context}.held`", builds)
        menus = json.loads(read('package.json'))['contributes']['menus']['view/item/context']
        offered = [m for m in menus if m['command'] == 'diloom.builds.mergeBase']
        self.assertEqual([(m['when'], m['group']) for m in offered],
                         [('view == diloom.builds && viewItem == build-run-ready.held', 'inline@0')],
                         'on the line of a held run only')
        title = [c['title'] for c in json.loads(read('package.json'))['contributes']['commands']
                 if c['command'] == 'diloom.builds.mergeBase']
        self.assertEqual(title, ['Merge the base'])
        for command in ('diloom.builds.review', 'diloom.builds.submit', 'diloom.builds.discard'):
            # still a ready run: reviewed, submitted again or discarded from its line as one (vscode.builds.013)
            self.assertTrue(any(shown(m['when'], 'build-run-ready.held') for m in menus if m['command'] == command),
                            command)
        self.assertIn("this.exec(item.project, ['merge-base', r.ref])", builds)
        self.assertIn("showTextDocument(vscode.Uri.file(file)", builds)
        self.assertIn("registerCommand('diloom.builds.mergeBase'", read('src', 'extension.ts'))
        merged = {'ref': '12', 'message': '', 'conflicts': [
            {'path': 'shop/orders.py', 'file': '/tmp/w/12/shop/orders.py', 'of': 'code'}]}
        out = runs('runs.mergedBase(r, m)', r=held, m=merged)
        self.assertEqual(out['open'], ['/tmp/w/12/shop/orders.py'], 'shop/orders.py opens with its conflict')
        self.assertIn('main is merged in the work on #12', out['message'])
        self.assertIn('shop/orders.py', out['message'])
        self.assertIn('submit the run again', out['message'])
        out = runs('runs.mergedBase(r, m)', r=held, m=dict(merged, conflicts=[]))
        self.assertEqual(out['open'], [])
        self.assertIn('without conflict', out['message'])


if __name__ == '__main__':
    unittest.main()


class SwitchTurnsTheAutomaticModeOnAndOff(unittest.TestCase):
    """vscode.builds.015"""

    def test_turning_it_on(self):
        package = json.loads(read('package.json'))
        titles = {m['command']: m['when'] for m in package['contributes']['menus']['view/title']}
        # one switch at a time: the action that changes the current mode
        self.assertEqual(titles['diloom.builds.autoOn'], 'view == diloom.builds && !config.diloom.agent.auto')
        self.assertEqual(titles['diloom.builds.autoOff'], 'view == diloom.builds && config.diloom.agent.auto')
        builds = read('src', 'builds.ts')
        # set for every window, and a ticket looked for at once
        self.assertIn(".update('auto', on, vscode.ConfigurationTarget.Global)", builds)
        self.assertIn('if (on) { await this.tick(); }', builds)
        extension = read('src', 'extension.ts')
        self.assertIn("registerCommand('diloom.builds.autoOn', () => builds.setAuto(true))", extension)
        self.assertIn("registerCommand('diloom.builds.autoOff', () => builds.setAuto(false))", extension)
