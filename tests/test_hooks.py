"""precommit on a throwaway git repository (Odoo profile, no model call)."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
os.environ.setdefault('SPEC_LLM_USAGE_LOG', os.devnull)   # delegated requests log their size
import hooks  # noqa: E402
import spec_lib as sl  # noqa: E402

CONTROLLER = '''from odoo import http
from odoo.http import request


class Shop(http.Controller):

    def _check_captcha(self):
        return True

    @http.route('/shop/order', auth='public')
    def order(self, **post):
        if not self._check_captcha():
            return 'no'
        request.env['shop.order'].sudo().create({'name': post.get('name')})
'''
MODEL = '''from odoo import models


class Order(models.Model):
    _name = 'shop.order'

    def action_cancel(self):
        self.write({'state': 'cancel'})
'''
SPEC = '''---
id: cap.shop.orders
type: capability
module: shop
title: Orders
status: draft
---
# Orders

## Requirements

### Requirement: Cancel an order
`shop.orders.001` · **assumed** · cancel

The system SHALL cancel an order.

- Code: `models/order.py::Order.action_cancel`

#### Scenario: cancel
- **GIVEN** an order
- **WHEN** it is cancelled
- **THEN** its state is cancel
'''


def git(root, *args):
    subprocess.run(['git', '-C', root, '-c', 'user.email=t@t', '-c', 'user.name=t'] + list(args),
                   check=True, capture_output=True)


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


class TestPrecommit(unittest.TestCase):

    def test_guard_lost_and_renamed_anchor(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'shop/__manifest__.py', "{'name': 'Shop'}")
            put(root, 'shop/controllers/main.py', CONTROLLER)
            put(root, 'shop/models/order.py', MODEL)
            put(root, 'openspec/specs/shop/orders/spec.md', SPEC)
            git(root, 'init', '-q')
            git(root, 'add', '-A')
            git(root, 'commit', '-qm', 'init')
            put(root, 'shop/controllers/main.py', CONTROLLER.replace('if not self._check_captcha():', 'if False:'))
            put(root, 'shop/models/order.py', MODEL.replace('action_cancel', 'action_abort'))
            git(root, 'add', '-A')
            project = sl.configure(root, None)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = hooks.precommit(project, strict=True)
            text = out.getvalue()
            self.assertEqual(rc, 1, text)
            self.assertIn('guard server -> none', text)
            self.assertIn('shop.orders.001 cites `shop/models/order.py::Order.action_cancel`', text)
            self.assertIn('renamed to `shop/models/order.py::Order.action_abort`', text)

    def test_prepush_branch_without_provider(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'shop/__manifest__.py', "{'name': 'Shop'}")
            put(root, 'shop/controllers/main.py', CONTROLLER)
            put(root, 'shop/models/order.py', MODEL)
            put(root, 'openspec/specs/shop/orders/spec.md', SPEC)
            git(root, 'init', '-q')
            git(root, 'add', '-A')
            git(root, 'commit', '-qm', 'init')
            git(root, 'update-ref', 'refs/remotes/origin/19.0', 'HEAD')
            git(root, 'checkout', '-q', '-b', '19.0-feature')
            put(root, 'shop/controllers/main.py', CONTROLLER.replace('if not self._check_captcha():', 'if False:'))
            git(root, 'commit', '-qam', 'change')
            out = io.StringIO()
            # no model, and not the merge request of the pipeline that runs this test
            env = {k: os.environ.pop(k) for k in list(os.environ)
                   if k.startswith(('SPEC_', 'GITHUB_', 'GITLAB_', 'GITEA_', 'FORGEJO_', 'BITBUCKET_', 'CI_'))}
            try:
                with contextlib.redirect_stdout(out):
                    rc = hooks.prepush(sl.configure(root, None), strict=True)
            finally:
                os.environ.update(env)
            text = out.getvalue()
            self.assertEqual(rc, 0, text)                     # warnings only
            self.assertIn('guard server -> none', text)
            self.assertIn('diloom drift --delegate', text)

    def test_nothing_relevant_is_silent(self):
        with tempfile.TemporaryDirectory() as root:
            put(root, 'shop/__manifest__.py', "{'name': 'Shop'}")
            put(root, 'README.md', 'x')
            git(root, 'init', '-q')
            git(root, 'add', '-A')
            git(root, 'commit', '-qm', 'init')
            put(root, 'README.md', 'y')
            git(root, 'add', '-A')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = hooks.precommit(sl.configure(root, None), strict=True)
            self.assertEqual((rc, out.getvalue()), (0, ''))


if __name__ == '__main__':
    unittest.main()
