"""Profile fastapi: a Python web back end and a Vue front end in one repository.
Routes in an application factory, their dependencies as guards, Vue actions,
front calls linked to routes, declared rules from a SQL schema, init detection
(no model, no network)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import declared  # noqa: E402
import entries as en  # noqa: E402
import init_project  # noqa: E402
import spec_lib as sl  # noqa: E402

API = '''from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id    INTEGER PRIMARY KEY,
    login TEXT NOT NULL UNIQUE,
    role  TEXT NOT NULL CHECK (role IN ('reader', 'admin')),
    team  INTEGER REFERENCES teams (id) ON DELETE CASCADE
);
"""


def create_app():
    app = FastAPI()

    def current_user():
        return None

    def require(role):
        def dependency(user=Depends(current_user)):
            if not user.can(role):
                raise HTTPException(403, "no")
            return user
        return dependency

    Reader = Annotated[dict, Depends(require("reader"))]
    Admin = Annotated[dict, Depends(require("admin"))]

    @app.get("/api/docs")
    def list_docs(user: Reader):
        return search.run()

    @app.delete("/api/docs/{doc_id}")
    def delete_doc(doc_id: int, user: Admin):
        db.execute("DELETE FROM docs WHERE id = ?", (doc_id,))

    @app.post("/api/login")
    def login(body: dict):
        return {}

    return app
'''

CLIENT = '''async function request(method, path) {
  return fetch(`/api${path}`, { method })
}
const get = (path) => request('GET', path)
const del = (path) => request('DELETE', path)
export const api = {
  docs: () => get('/docs'),
  removeDoc: (id) => del(`/docs/${id}`),
}
'''

VIEW = '''<script setup>
import { ref } from 'vue'
import { api, isAdmin } from '../api'
const rows = ref([])
async function load() {
  rows.value = await api.docs()
}
async function remove(row) {
  await api.removeDoc(row.id)
  await load()
}
</script>

<template>
  <div>
    <Button label="Reload" @click="load" />
    <div v-for="row in rows" :key="row.id">
      <Button v-if="isAdmin()" label="Delete" @click="remove(row)" />
    </div>
  </div>
</template>
'''


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


class TestFastapiVue(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.cache = os.environ.get('DILOOM_CACHE')
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['DILOOM_CACHE'] = os.path.join(self.tmp.name, 'cache')
        self.root = root = os.path.join(self.tmp.name, 'repo')
        put(root, 'pyproject.toml', '[project]\nname = "x"\ndependencies = ["fastapi>=0.115"]\n')
        put(root, 'src/app/__init__.py', '')
        put(root, 'src/app/api.py', API)
        put(root, 'src/app/search.py', 'def run():\n    return []\n')
        put(root, 'tests/test_api.py', 'def test_docs(client):\n    assert client.get("/api/docs")\n')
        put(root, 'frontend/package.json', '{"dependencies": {"vue": "^3.5.0"}}')
        put(root, 'frontend/src/api.js', CLIENT)
        put(root, 'frontend/src/components/DocsView.vue', VIEW)
        put(root, 'openspec/roles.yml', '- id: role.reader\n  grants: [reader]\n'
                                        '- id: role.admin\n  grants: [admin, isAdmin()]\n')

    def tearDown(self):
        sl.PROJECT = self.previous
        if self.cache is None:
            os.environ.pop('DILOOM_CACHE', None)
        else:
            os.environ['DILOOM_CACHE'] = self.cache
        self.tmp.cleanup()

    def configure(self):
        units, _sizes = init_project.propose_python_web_units(self.root)
        lines = ['profile: fastapi', 'tests: [tests/]', 'units:'] + [
            '  %s: [%s]' % (u, ', '.join(p)) for u, p in units.items()]
        put(self.root, 'openspec/config.yaml', '\n'.join(lines) + '\n')
        return sl.configure(self.root)

    def test_detection_and_units(self):
        self.assertEqual(init_project.detect_profile(self.root), 'fastapi')
        units, _ = init_project.propose_python_web_units(self.root)
        self.assertEqual(units, {'app': ['src/app', 'tests'], 'interface': ['frontend/src']})
        self.assertEqual(set(init_project.propose_python_web_roles(self.root)), {'reader', 'admin'})

    def test_symbols_entries_and_links(self):
        project = self.configure()
        back = {s.name: s for s in sl.module_symbols(project.code_root, 'app')}
        self.assertEqual(back['delete_doc'].kind, 'route')
        self.assertEqual((back['delete_doc'].info['verb'], back['delete_doc'].info['uri']),
                         ('delete', '/api/docs/{doc_id}'))
        self.assertEqual(back['delete_doc'].info['guards'], ["require('admin')"])
        self.assertEqual(back['login'].info['guards'], [])
        self.assertTrue(back['create_app'].info.get('factory'))
        self.assertEqual(back['SCHEMA'].kind, 'schema')
        self.assertEqual(back['test_docs'].kind, 'test')
        front = {s.name: s for s in sl.module_symbols(project.code_root, 'interface')}
        self.assertEqual(front['DocsView.remove'].kind, 'ui_action')
        self.assertEqual(front['DocsView'].info['guarded_actions'], {'remove': ['isAdmin()']})
        self.assertIn('api.removeDoc', front)
        data = en.build(project, 'interface', use_semgrep=False)
        sheets = {e['key'].split('::')[1]: e for e in data['entries']}
        remove = sheets['DocsView.remove']
        # the screen hides the button, and the route checks the role: guarded by the route
        self.assertIn('src/app/api.py::delete_doc', remove['calls'])
        self.assertEqual(remove['guard'], 'route')
        self.assertIn('DELETE /api/docs/{doc_id}', remove['guard_evidence'])
        back_sheets = {e['key'].split('::')[1]: e for e in en.build(project, 'app', use_semgrep=False)['entries']}
        self.assertTrue(back_sheets['login']['public'])
        self.assertIn('src/app/search.py::run', back_sheets['list_docs']['calls'])     # search.run(

    def test_declared(self):
        project = self.configure()
        facts = declared.build(project, 'app')
        routes = {f['subject']: f for f in facts if f.get('scope') == 'route'}
        self.assertEqual(routes['the route `DELETE /api/docs/{doc_id}`']['roles'], ['role.admin'])
        self.assertTrue(routes['the route `POST /api/login`']['public'])
        rules = {(f['rule'], tuple(f.get('fields') or [])): f for f in facts if f['kind'] == 'constraint'}
        self.assertIn(('unique', ('login',)), rules)
        self.assertEqual(rules[('choice', ('role',))]['detail'], '`reader`, `admin`')
        self.assertEqual(rules[('foreign', ('team',))]['detail'], '`teams` (on delete: cascade)')
        self.assertIn(('required', ('login',)), rules)
        ui = [f for f in declared.build(project, 'interface') if f.get('scope') == 'button']
        self.assertEqual((ui[0]['roles'], ui[0]['subject']),
                         (['role.admin'], 'the action `remove` of the `DocsView` screen'))
        self.assertTrue(all(r['code'] for r in declared.requirements(facts)))


if __name__ == '__main__':
    unittest.main()
