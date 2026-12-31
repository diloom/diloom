"""diloom story: a product told release by release (cap.review.behaviour)."""
import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli  # noqa: E402
import story  # noqa: E402
import test_behaviour as tb  # noqa: E402


class StoryTest(tb.Repo):

    def release(self, tag, files):
        self.commit(files)
        self.git('tag', tag)

    def three(self):
        self.git('tag', 'v1.0.0')
        self.release('v1.1.0', {'app/routers/orders.py': tb.ORDERS.replace('user=Depends(get_admin_user)',
                                                                           'user: CurrentUser')})
        self.git('tag', 'v1.2.0-rc1')
        self.release('v1.2.0', {'app/pay.py': 'from .main import app\n@app.post("/api/v1/gift-cards/<b>")\n'
                                              'def pay(): ...\n', 'app/routers/users.py': ''})

    def test_each_release_against_the_one_before(self):
        """review.behaviour.007"""
        self.three()
        told = story.build(self.repo, workers=1)
        self.assertEqual((told['first']['tag'], told['first']['routes_read']), ('v1.0.0', 3))
        self.assertEqual([r['tag'] for r in told['releases']], ['v1.1.0', 'v1.2.0'])
        guard, last = told['releases']
        self.assertEqual([x['path'] for x in guard['changed']], ['/api/orders/{id}'])
        self.assertEqual(last['areas'], [{'name': 'gift cards', 'routes': 1, 'new': True}])
        self.assertEqual(last['gone'], [{'name': 'users', 'routes': 1}])
        self.assertEqual(last['routes_read'], 3)

    def test_the_page_stands_alone(self):
        """review.behaviour.007: one file, nothing loaded from elsewhere, text escaped."""
        self.three()
        out = os.path.join(self.repo, 'story.html')
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(cli.main(['story', '--repo', self.repo, '--name', 'Shop <1>', '--output', out]), 0)
        self.assertIn('v1.0.0 to v1.2.0, 3 to 3 routes', said.getvalue())
        with open(out, encoding='utf-8') as fh:
            page = fh.read()
        self.assertIn('<h1>Shop &lt;1&gt;, told by its code</h1>', page)
        self.assertIn('The guard of a route changed once.', page)
        self.assertIn('get_admin_user → get_current_user', page)
        self.assertNotRegex(page, r'<(?:script|link|img)|@import|url\(')

    def test_releases_that_cannot_be_read_are_left_out(self):
        """review.behaviour.007: a server written again in another language does not serve zero routes."""
        self.three()
        self.release('v2.0.0', {p: '' for p in ('app/main.py', 'app/routers/orders.py', 'app/pay.py')})
        told = story.build(self.repo, workers=1)
        self.assertEqual([r['tag'] for r in told['releases']], ['v1.1.0', 'v1.2.0'])
        self.assertEqual(told['unread'], ['v2.0.0'])
        self.assertIn('No route could be read in v2.0.0', story.page(told, 'Shop'))

    def test_one_release_per_minor_version(self):
        """review.behaviour.007"""
        for tag in ('v0.1.0', 'v0.1.1', 'v0.2.0', 'nightly', 'v0.2.1', 'v0.3-dev'):
            self.git('tag', tag)
        self.assertEqual(sorted(t for t, _d in story.releases(self.repo, 3)), ['v0.1.0', 'v0.2.0', 'v0.3-dev'])
        self.assertEqual(len(story.releases(self.repo)), 5)

    def test_a_repository_without_releases(self):
        """review.behaviour.007"""
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(['story', '--repo', self.repo]), 2)
        self.assertIn('fewer than two releases', err.getvalue())
        self.assertEqual(story.area('/api/v1/{id}/user-cards.ics'), 'user cards')


if __name__ == '__main__':
    unittest.main()
