"""TypeScript / Next.js adapter and the nextjs pack."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import spec_lib as sl  # noqa: E402

try:
    import ts_next
    import tree_sitter_typescript  # noqa: F401
except ImportError:  # pragma: no cover
    ts_next = None


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


@unittest.skipIf(ts_next is None, 'tree-sitter-typescript not installed')
class TestAdapter(unittest.TestCase):

    def test_kinds(self):
        route = ts_next.parse_ts('app/api/items/[id]/route.ts',
                                 'export async function DELETE(req: Request, { params }) {\n'
                                 '  await db.item.delete({ where: { id: params.id } });\n}\n')
        self.assertEqual([(s.name, s.kind) for s in route], [('DELETE', 'route')])
        self.assertEqual(route[0].info['url'], '/api/items/[id]')
        page = ts_next.parse_ts('app/e/[id]/page.tsx',
                                'export default function Page({ params }) {\n'
                                '  const handleDelete = async () => { await api.delete(params.id) };\n'
                                '  return <button onClick={handleDelete}>x</button>;\n}\n')
        kinds = {s.name: s.kind for s in page}
        self.assertEqual(kinds['Page'], 'page')
        self.assertEqual(kinds['Page.handleDelete'], 'ui_action')
        action = ts_next.parse_ts('app/actions.ts', "'use server';\nexport async function save(f) { }\n")
        self.assertEqual(action[0].kind, 'server_action')
        tests = ts_next.parse_ts('app/x.test.ts', "it('adds `one`', () => {});\n", is_test=True)
        self.assertEqual([(s.name, s.kind) for s in tests], [("adds 'one'", 'test')])

    def test_entries_follow_handlers_to_the_api(self):
        import entries
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as specs:
            put(root, 'package.json', '{"dependencies": {"next": "14"}}')
            put(root, 'app/utils/api.ts',
                'export const removeItem = async (id: string) => {\n'
                '  return axiosClient.delete(`/items/${id}`);\n};\n')
            put(root, 'app/items/page.tsx',
                'import { useMutation } from "@tanstack/react-query";\n'
                'import { removeItem } from "../utils/api";\n'
                'export default function Page() {\n'
                '  const { mutate } = useMutation({ mutationFn: removeItem });\n'
                '  const handleDelete = (id: string) => { mutate(id); };\n'
                '  return <button onClick={() => handleDelete("1")}>x</button>;\n}\n')
            put(specs, 'openspec/config.yml',
                'profile: nextjs\ncode_root: %s\nunits:\n  items: [app/items]\n  socle: [app]\n' % root)
            project = sl.configure(root, specs)
            data = entries.build(project, 'items', use_semgrep=False)
            sheets = {e['key'].split('::')[1]: e for e in data['entries']}
            self.assertIn('write', sheets['Page.handleDelete']['effects'])
            self.assertIn('app/utils/api.ts::removeItem', sheets['Page.handleDelete']['calls'])


if __name__ == '__main__':
    unittest.main()
