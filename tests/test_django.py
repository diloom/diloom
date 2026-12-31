"""Profile django: a Django back end (Django REST framework) and a Next.js front end
in one repository. Detection and units, routes of the URL configuration and the
routers, permissions as guards, declared rules, front calls linked to routes,
tests linked to what they exercise, extraction requests by API resource
(cap.profiles.django; no model, no network)."""
import ast
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
import build_graph  # noqa: E402
import declared  # noqa: E402
import django_profile  # noqa: E402
import entries as en  # noqa: E402
import init_project  # noqa: E402
import pipeline  # noqa: E402
import spec_lib as sl  # noqa: E402

SETTINGS = '''INSTALLED_APPS = ["django.contrib.auth", "rest_framework", "core"]
ROOT_URLCONF = "impress.urls"
API_VERSION = "v1.0"
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
'''

ROOT_URLS = '''from django.urls import include, path

urlpatterns = [
    path("", include("core.urls")),
]
'''

CORE_URLS = '''from django.conf import settings
from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from core.api import viewsets
from . import views

router = DefaultRouter()
router.register("documents", viewsets.DocumentViewSet, basename="documents")

document_related_router = DefaultRouter()
document_related_router.register("accesses", viewsets.DocumentAccessViewSet, basename="document_accesses")
document_related_router.register("invitations", viewsets.InvitationViewSet, basename="invitations")
document_related_router.register("ask-for-access", viewsets.DocumentAskForAccessViewSet, basename="ask")

urlpatterns = [
    path(
        f"api/{settings.API_VERSION}/",
        include(
            [
                *router.urls,
                re_path(r"^documents/(?P<resource_id>[0-9a-z-]*)/", include(document_related_router.urls)),
                path("health/", views.health),
                path("exports/<uuid:pk>/", views.export_document),
            ]
        ),
    ),
]
'''

VIEWSETS = '''from rest_framework import decorators, mixins, permissions, viewsets
from rest_framework.response import Response

from core import models
from core.api import serializers
from core.api.permissions import AccessPermission


class DocumentViewSet(viewsets.ModelViewSet):
    """Documents a user reads and writes."""

    queryset = models.Document.objects.all()
    serializer_class = serializers.DocumentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        serializer.save(creator=self.request.user)

    @decorators.action(detail=True, methods=["post"], url_path="duplicate")
    def duplicate(self, request, pk=None):
        document = self.get_object()
        copy = models.Document.objects.create(title=document.title)
        return Response({"id": str(copy.id)})

    @decorators.action(detail=True, methods=["get"], permission_classes=[permissions.AllowAny])
    def preview(self, request, pk=None):
        return Response({"title": self.get_object().title})


class DocumentAccessViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = models.DocumentAccess.objects.all()
    serializer_class = serializers.DocumentAccessSerializer
    permission_classes = [AccessPermission]

    def perform_create(self, serializer):
        serializer.save(document_id=self.kwargs["resource_id"])


class InvitationViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin,
                        viewsets.GenericViewSet):
    queryset = models.Invitation.objects.all()
    serializer_class = serializers.InvitationSerializer


class DocumentAskForAccessViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    queryset = models.DocumentAskForAccess.objects.all()
    serializer_class = serializers.DocumentAskForAccessSerializer
    permission_classes = [permissions.IsAuthenticated]

    @decorators.action(detail=True, methods=["post"])
    def accept(self, request, resource_id=None, pk=None):
        ask = self.get_object()
        ask.accept()
        return Response(status=204)
'''

VIEWS = '''from django.contrib.auth.decorators import login_required
from django.http import JsonResponse


def health(request):
    return JsonResponse({"status": "ok"})


@login_required
def export_document(request, pk):
    return JsonResponse({"id": str(pk)})
'''

MODELS = '''from django.core.validators import MinLengthValidator
from django.db import models


class RoleChoices(models.TextChoices):
    READER = "reader", "Reader"
    EDITOR = "editor", "Editor"
    OWNER = "owner", "Owner"


class Document(models.Model):
    title = models.CharField(max_length=255, validators=[MinLengthValidator(1)])
    slug = models.SlugField(unique=True)


class DocumentAccess(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="accesses")
    user = models.ForeignKey("User", null=True, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=RoleChoices.choices, default=RoleChoices.READER)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "document"],
                condition=models.Q(user__isnull=False),
                name="unique_document_user",
                violation_error_message="This user is already in this document.",
            ),
            models.CheckConstraint(
                check=models.Q(user__isnull=False) | models.Q(team__gt=""),
                name="check_access_user_or_team",
            ),
        ]


class Invitation(models.Model):
    email = models.EmailField()
    document = models.ForeignKey(Document, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("email", "document")


class DocumentAskForAccess(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)

    def accept(self):
        DocumentAccess.objects.create(document=self.document, role=RoleChoices.READER)
'''

SERIALIZERS = '''from rest_framework import serializers

from core import models


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.Document
        fields = ["id", "title"]


class DocumentAccessSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.DocumentAccess
        fields = ["id", "user", "role"]

    def validate_role(self, value):
        if value == "owner":
            raise serializers.ValidationError("Only an owner can give the owner role.")
        return value


class InvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.Invitation
        fields = ["id", "email"]


class DocumentAskForAccessSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.DocumentAskForAccess
        fields = ["id"]
'''

PERMISSIONS = '''from rest_framework import permissions


class AccessPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        return obj.document.get_role(request.user) in ("owner", "editor")
'''

BACK_TEST = '''import pytest
from rest_framework.test import APIClient

from core import factories

pytestmark = pytest.mark.django_db


def test_api_document_accesses_create_authenticated_owner():
    user = factories.UserFactory()
    document = factories.DocumentFactory()
    client = APIClient()
    client.force_login(user)
    response = client.post(
        f"/api/v1.0/documents/{document.id!s}/accesses/",
        {"user": str(user.id), "role": "reader"},
        format="json",
    )
    assert response.status_code == 201
'''

FACTORIES = '''class UserFactory:
    pass


class DocumentFactory:
    pass
'''

FETCH = '''export const baseApiUrl = (version = '1.0') => `/api/v${version}/`;

export const fetchAPI = async (input: string, init?: RequestInit) => {
  return fetch(`${baseApiUrl()}${input}`, { credentials: 'include', ...init });
};
'''

HOOK = '''import { useMutation } from '@tanstack/react-query';

import { fetchAPI } from '@/api/fetchApi';

export function useCreateDocAccess() {
  return useMutation({
    mutationFn: async ({ docId, ...body }) => {
      const response = await fetchAPI(`documents/${docId}/accesses/`, {
        method: 'POST',
        body: JSON.stringify(body),
      });
      return response.json();
    },
  });
}
'''

MODAL = '''import { useCreateDocAccess } from '../api/useCreateDocAccess';

export const DocShareModal = ({ doc, user }) => {
  const createAccess = useCreateDocAccess();
  const handleShare = () => {
    createAccess.mutate({ docId: doc.id, user: user.id, role: 'reader' });
  };
  return <button onClick={handleShare}>Share</button>;
};
'''

E2E = '''import { expect, test } from '@playwright/test';

test('it shares a document with a reader', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Share' }).click();
  const created = page.waitForResponse(
    (response) => response.url().includes('/accesses/') && response.request().method() === 'POST',
  );
  await page.getByRole('button', { name: 'Invite' }).click();
  expect((await created).status()).toBe(201);
});
'''


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


class TestDjango(unittest.TestCase):

    def setUp(self):
        self.previous = sl.PROJECT
        self.cache = os.environ.get('DILOOM_CACHE')
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['DILOOM_CACHE'] = os.path.join(self.tmp.name, 'cache')
        self.root = root = os.path.join(self.tmp.name, 'repo')
        put(root, 'backend/pyproject.toml', '[project]\nname = "impress"\n'
                                            'dependencies = ["django>=5.1", "djangorestframework>=3.15"]\n')
        put(root, 'backend/manage.py', 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", '
                                       '"impress.settings")\n')
        put(root, 'backend/impress/__init__.py', '')
        put(root, 'backend/impress/settings.py', SETTINGS)
        put(root, 'backend/impress/urls.py', ROOT_URLS)
        put(root, 'backend/core/__init__.py', '')
        put(root, 'backend/core/apps.py', 'from django.apps import AppConfig\n\n\nclass CoreConfig(AppConfig):\n'
                                          '    name = "core"\n')
        put(root, 'backend/core/urls.py', CORE_URLS)
        put(root, 'backend/core/views.py', VIEWS)
        put(root, 'backend/core/models.py', MODELS)
        put(root, 'backend/core/factories.py', FACTORIES)
        put(root, 'backend/core/api/__init__.py', '')
        put(root, 'backend/core/api/viewsets.py', VIEWSETS)
        put(root, 'backend/core/api/serializers.py', SERIALIZERS)
        put(root, 'backend/core/api/permissions.py', PERMISSIONS)
        put(root, 'backend/core/migrations/__init__.py', '')
        put(root, 'backend/core/migrations/0001_initial.py', 'from django.db import migrations\n\n\n'
                                                             'class Migration(migrations.Migration):\n'
                                                             '    def forwards(self):\n        pass\n')
        put(root, 'backend/core/static/core/app.min.js', 'function a(){}\n')
        put(root, 'backend/core/tests/__init__.py', '')
        put(root, 'backend/core/tests/test_api_document_accesses.py', BACK_TEST)
        put(root, 'frontend/package.json', '{"dependencies": {"next": "15.0.3", "react": "19.0.0"}, '
                                           '"devDependencies": {"@playwright/test": "1.48.2"}}')
        put(root, 'frontend/src/api/fetchApi.ts', FETCH)
        put(root, 'frontend/src/features/docs/doc-share/api/useCreateDocAccess.ts', HOOK)
        put(root, 'frontend/src/features/docs/doc-share/components/DocShareModal.tsx', MODAL)
        put(root, 'frontend/e2e/doc-share.spec.ts', E2E)
        put(root, 'frontend/.next/server/chunks/app.js', 'export function built() {}\n')
        put(root, 'frontend/node_modules/react/index.js', 'export function createElement() {}\n')
        put(root, 'openspec/roles.yml', '- id: role.user\n  grants: [IsAuthenticated, login_required]\n'
                                        '- id: role.editor\n  grants: [AccessPermission]\n')

    def tearDown(self):
        sl.PROJECT = self.previous
        if self.cache is None:
            os.environ.pop('DILOOM_CACHE', None)
        else:
            os.environ['DILOOM_CACHE'] = self.cache
        self.tmp.cleanup()

    def configure(self):
        units, _sizes = django_profile.propose_units(self.root)
        lines = ['profile: django', 'units:'] + ['  %s: [%s]' % (u, ', '.join(p)) for u, p in units.items()]
        put(self.root, 'openspec/config.yaml', '\n'.join(lines) + '\n')
        return sl.configure(self.root)

    def routes(self, project, unit='core'):
        return {s.name: s for s in sl.module_symbols(project.code_root, unit) if s.kind == 'route'}

    # profiles.django.001
    def test_a_django_back_end_beside_a_next_js_front_end(self):
        put(self.root, 'package.json', '{"workspaces": ["frontend"], "devDependencies": {"next": "15.0.3"}}')
        self.assertEqual(init_project.detect_profile(self.root), 'django')
        # a settings module alone is enough, and the FastAPI and Next.js projects stay theirs
        os.remove(os.path.join(self.root, 'backend/pyproject.toml'))
        os.remove(os.path.join(self.root, 'backend/manage.py'))
        self.assertEqual(init_project.detect_profile(self.root), 'django')
        other = os.path.join(self.tmp.name, 'other')
        put(other, 'pyproject.toml', '[project]\ndependencies = ["fastapi>=0.115", "django-environ"]\n')
        self.assertEqual(init_project.detect_profile(other), 'fastapi')

    # profiles.django.002
    def test_a_back_end_and_a_front_end(self):
        units, sizes = django_profile.propose_units(self.root)
        self.assertEqual(dict(units), {'core': ['backend/core'], 'frontend': ['frontend']})
        project = self.configure()
        core, front = project.unit_files('core'), project.unit_files('frontend')
        self.assertIn('backend/core/tests/test_api_document_accesses.py', core)     # its own tests
        self.assertIn('frontend/e2e/doc-share.spec.ts', front)
        for files in (core, front):
            self.assertFalse([f for f in files if '/migrations/' in f], files)
            self.assertFalse([f for f in files if '/settings' in f or '/static/' in f
                              or '/.next/' in f or '/node_modules/' in f], files)
        self.assertTrue(project.is_test('backend/core/tests/test_api_document_accesses.py'))
        self.assertTrue(project.is_test('frontend/e2e/doc-share.spec.ts'))

    # profiles.django.003
    def test_an_extra_action_of_a_view_set(self):
        routes = self.routes(self.configure())
        got = {n: (s.info['verb'].upper(), s.info['uri']) for n, s in routes.items()
               if n.startswith('DocumentViewSet.')}
        self.assertEqual(got, {
            'DocumentViewSet.list': ('GET', '/api/v1.0/documents/'),
            'DocumentViewSet.create': ('POST', '/api/v1.0/documents/'),
            'DocumentViewSet.retrieve': ('GET', '/api/v1.0/documents/{pk}/'),
            'DocumentViewSet.update': ('PUT', '/api/v1.0/documents/{pk}/'),
            'DocumentViewSet.partial_update': ('PATCH', '/api/v1.0/documents/{pk}/'),
            'DocumentViewSet.destroy': ('DELETE', '/api/v1.0/documents/{pk}/'),
            'DocumentViewSet.duplicate': ('POST', '/api/v1.0/documents/{pk}/duplicate/'),
            'DocumentViewSet.preview': ('GET', '/api/v1.0/documents/{pk}/preview/'),
        })
        # the extra action is its method; an inherited action sits on the class line
        self.assertEqual(routes['DocumentViewSet.duplicate'].path, 'backend/core/api/viewsets.py')
        self.assertIn('def duplicate', en.Analyzer(sl.PROJECT, en.load_pack('django'), list(routes.values()))
                      .body(routes['DocumentViewSet.duplicate']))
        self.assertEqual(routes['DocumentViewSet.list'].start, routes['DocumentViewSet.destroy'].start)
        # nested router under a regex path, function views of the URL configuration
        self.assertEqual(routes['DocumentAccessViewSet.create'].info['uri'],
                         '/api/v1.0/documents/{resource_id}/accesses/')
        self.assertEqual(routes['DocumentAskForAccessViewSet.accept'].info['uri'],
                         '/api/v1.0/documents/{resource_id}/ask-for-access/{pk}/accept/')
        self.assertEqual(routes['export_document'].info['uri'], '/api/v1.0/exports/{pk}/')
        entries = {e['key'].split('::')[1]: e for e in en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']}
        self.assertEqual(entries['DocumentViewSet.duplicate']['kind'], 'route')
        self.assertIn('write', entries['DocumentViewSet.duplicate']['effects'])

    # profiles.django.004
    def test_an_action_open_to_anyone(self):
        routes = self.routes(self.configure())
        viewset = {n: s for n, s in routes.items() if n.startswith('DocumentViewSet.')}
        for name, s in viewset.items():
            if name == 'DocumentViewSet.preview':
                self.assertTrue(s.info['public'])
                self.assertEqual(s.info['guards'], [])
            else:
                self.assertFalse(s.info['public'], name)
                self.assertEqual(s.info['guards'], ['IsAuthenticated'], name)
        self.assertEqual(routes['DocumentAccessViewSet.create'].info['guards'], ['AccessPermission'])
        self.assertEqual(routes['export_document'].info['guards'], ['login_required'])     # a decorator
        entries = {e['key'].split('::')[1]: e for e in en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']}
        self.assertTrue(entries['DocumentViewSet.preview']['public'])
        self.assertEqual(entries['DocumentViewSet.duplicate']['guard'], 'route')
        self.assertFalse(entries['DocumentViewSet.duplicate']['public'])

    # profiles.django.005
    def test_a_constraint_on_a_document(self):
        project = self.configure()
        facts = declared.build(project, 'core')
        rules = {(f['model'], f['rule'], tuple(f.get('fields') or [])): f for f in facts if f['kind'] == 'constraint'}
        unique = rules[('DocumentAccess', 'unique', ('user', 'document'))]
        self.assertEqual(unique['anchor'], 'backend/core/models.py::DocumentAccess')
        self.assertEqual(unique['message'], 'This user is already in this document.')
        self.assertIn('refuse two `DocumentAccess` records with the same `user`, `document`', unique['text'])
        self.assertIn(('DocumentAccess', 'check', ()), rules)
        self.assertIn(('Invitation', 'unique', ('email', 'document')), rules)
        self.assertIn(('Document', 'unique', ('slug',)), rules)
        self.assertEqual(rules[('DocumentAccess', 'choice', ('role',))]['detail'], '`reader`, `editor`, `owner`')
        self.assertEqual(rules[('Document', 'validation', ('title',))]['detail'], 'MinLengthValidator(1)')
        role = rules[('DocumentAccessSerializer', 'validation', ('role',))]
        self.assertEqual(role['anchor'], 'backend/core/api/serializers.py::DocumentAccessSerializer.validate_role')
        routes = {f['subject']: f for f in facts if f.get('scope') == 'route'}
        self.assertTrue(routes['the route `GET /api/v1.0/documents/{pk}/preview/`']['public'])
        self.assertEqual(routes['the route `POST /api/v1.0/documents/{resource_id}/accesses/`']['roles'],
                         ['role.editor'])
        self.assertIn('let signed-in users call the route `POST /api/v1.0/documents/{pk}/duplicate/`',
                      routes['the route `POST /api/v1.0/documents/{pk}/duplicate/`']['text'])
        self.assertTrue(all(r['code'] for r in declared.requirements(facts)))

    # profiles.django.006
    def test_sharing_a_document(self):
        project = self.configure()
        symbols = sl.module_symbols(project.code_root, 'core') + sl.module_symbols(project.code_root, 'frontend')
        analyzer = en.Analyzer(project, en.load_pack('django'), symbols)
        by_name = {s.name: s for s in symbols}
        create = 'backend/core/api/viewsets.py::DocumentAccessViewSet.create'
        hook = by_name['useCreateDocAccess']
        self.assertEqual([r.key for r in analyzer.http_targets(hook)], [create])
        # the screen, the client call and the view: one call chain
        modal = by_name['DocShareModal']
        self.assertIn(create, [m.key for m in analyzer.closure(modal)])
        self.assertIn(hook.key, [m.key for m in analyzer.closure(modal)])

    # profiles.django.007
    def test_a_back_end_test_and_a_browser_test(self):
        project = self.configure()
        put(self.root, 'openspec/specs/core/sharing/spec.md', '')
        graph, _g = build_graph.build(self.root)
        tests = graph['index']['exercises']
        back = 'backend/core/tests/test_api_document_accesses.py::' \
               'test_api_document_accesses_create_authenticated_owner'
        browser = 'frontend/e2e/doc-share.spec.ts::it shares a document with a reader'
        self.assertEqual(set(tests), {back, browser})
        create = 'backend/core/api/viewsets.py::DocumentAccessViewSet.create'
        self.assertIn(create, tests[back])
        self.assertIn('backend/core/factories.py::DocumentFactory', tests[back])
        self.assertNotIn('backend/core/api/viewsets.py::DocumentAccessViewSet.list', tests[back])
        self.assertEqual(tests[browser], [create])
        kinds = {s.key: s.kind for u in project.all_units() for s in sl.module_symbols(project.code_root, u)}
        self.assertEqual((kinds[back], kinds[browser]), ('test', 'test'))

    # profiles.django.008
    def test_the_sharing_of_a_document(self):
        os.remove(os.path.join(self.root, 'frontend/src/features/docs/doc-share/api/useCreateDocAccess.ts'))
        os.remove(os.path.join(self.root, 'frontend/src/features/docs/doc-share/components/DocShareModal.tsx'))
        files = {'accesses': [], 'invitations': [], 'ask-for-access': []}
        hooks = {'accesses': [('useDocAccessList', '', ''), ('useCreateDocAccess', '', 'POST'),
                              ('useUpdateDocAccess', '${id}/', 'PATCH'), ('useDeleteDocAccess', '${id}/', 'DELETE')],
                 'invitations': [('useInvitationList', '', ''), ('useCreateInvitation', '', 'POST'),
                                 ('useDeleteInvitation', '${id}/', 'DELETE')],
                 'ask-for-access': [('useAskAccessList', '', ''), ('useCreateAskAccess', '', 'POST'),
                                    ('useAcceptAskAccess', '${id}/accept/', 'POST')]}
        n = 0
        for res, items in hooks.items():
            for hook, detail, verb in items:
                method = ", { method: '%s' }" % verb if verb else ''
                rel = 'frontend/src/features/docs/doc-share/api/%s.ts' % hook
                put(self.root, rel, "import { fetchAPI } from '@/api/fetchApi';\n\nexport async function %s(docId, id) "
                                    "{\n  return fetchAPI(`documents/${docId}/%s/%s`%s);\n}\n"
                    % (hook, res, detail, method))
                screen = hook[3:] + 'Button'
                rel2 = 'frontend/src/features/docs/doc-share/components/%s.tsx' % screen
                put(self.root, rel2, "import { %s } from '../api/%s';\n\nexport const %s = ({ docId }) => {\n"
                                     "  return <button onClick={() => %s(docId)}>Go</button>;\n};\n"
                    % (hook, hook, screen, hook))
                files[res] += [rel, rel2]
                n += 2
        self.assertEqual(n, 20)
        project = self.configure()
        stats = pipeline.bundle(project, 'core', 200_000)
        caps = {s[0] for s in stats}
        self.assertTrue({'accesses', 'invitations', 'ask_for_access'} <= caps, caps)
        self.assertFalse(caps - {'accesses', 'invitations', 'ask_for_access', 'documents', 'exports', 'health'},
                         caps)      # by resource, not one request per file (models, serializers...)
        out = project.openspec('specs', 'core', '_bundle')
        for res, cap in (('accesses', 'accesses'), ('invitations', 'invitations'),
                         ('ask-for-access', 'ask_for_access')):
            with open(os.path.join(out, cap + '.md'), encoding='utf-8') as fh:
                text = fh.read()
            for rel in files[res]:
                self.assertIn(rel, text, cap)
            for other, rels in files.items():
                if other != res:
                    self.assertFalse([r for r in rels if r in text], cap)
        with open(os.path.join(out, 'accesses.md'), encoding='utf-8') as fh:
            text = fh.read()
        for anchor in ('DocumentAccessViewSet.create', 'DocumentAccessViewSet.perform_create',
                       'DocumentAccessSerializer.validate_role', 'AccessPermission.has_object_permission',
                       'backend/core/models.py::DocumentAccess`'):
            self.assertIn(anchor, text)

    # profiles.django.013
    def test_the_sharing_of_a_front_end_document(self):
        share = 'frontend/src/features/docs/doc-share/'
        files = [share + 'api/useCreateDocAccess.ts', share + 'components/DocShareModal.tsx']
        for i, name in enumerate(('Members', 'Invitations', 'Requests', 'Link', 'Role', 'Search')):
            api = share + 'api/useDoc%s.ts' % name
            put(self.root, api, "import { fetchAPI } from '@/api/fetchApi';\n\nexport async function getDoc%s(docId) "
                                "{\n  return fetchAPI(`documents/${docId}/share-%d/`);\n}\n" % (name, i))
            hook = share + 'hooks/useShare%s.tsx' % name
            put(self.root, hook, "import { getDoc%s } from '../api/useDoc%s';\n\nexport function useShare%s(docId) "
                                 "{\n  return getDoc%s(docId);\n}\n" % (name, name, name, name))
            screen = share + 'components/Share%s.tsx' % name
            put(self.root, screen, "import { useShare%s } from '../hooks/useShare%s';\n\nexport const Share%s = "
                                   "({ docId }) => {\n  const data = useShare%s(docId);\n"
                                   "  return <div onClick={() => useShare%s(docId)}>{data}</div>;\n};\n"
                % (name, name, name, name, name))
            files += [api, hook, screen]
        self.assertEqual(len(files), 20)
        editor = 'frontend/src/features/docs/doc-editor/components/DocEditor.tsx'
        put(self.root, editor, "export const DocEditor = () => {\n  return <div onClick={() => save()}>Edit</div>;\n};\n")
        self.assertEqual(django_profile.feature_of(share + 'api/useCreateDocAccess.ts'),
                         'frontend/src/features/docs/doc-share')
        project = self.configure()
        stats = pipeline.bundle(project, 'frontend', 200_000)
        caps = {s[0] for s in stats}
        self.assertIn('doc_share', caps)
        self.assertIn('doc_editor', caps)          # another feature, its own request
        out = project.openspec('specs', 'frontend', '_bundle')
        with open(os.path.join(out, 'doc_share.md'), encoding='utf-8') as fh:
            text = fh.read()
        for rel in files:
            self.assertIn(rel, text)
        self.assertNotIn(editor, text)
        # not one request per file: none holds a file of the sharing feature but its own
        for cap in caps - {'doc_share'}:
            with open(os.path.join(out, cap + '.md'), encoding='utf-8') as fh:
                other = fh.read()
            self.assertFalse([r for r in files if '`%s::' % r in other], cap)

    # profiles.django.014
    def test_a_feature_holding_others(self):
        docs = 'frontend/src/features/docs/'
        put(self.root, docs + 'components/DocsGrid.tsx',
            "export const DocsGrid = () => {\n  return <div onClick={() => open()}>Docs</div>;\n};\n")
        features = {'doc_share': [docs + 'doc-share/api/useCreateDocAccess.ts',
                                  docs + 'doc-share/components/DocShareModal.tsx'],
                    'doc_export': [], 'doc_tree': []}
        for cap, folder, name in (('doc_export', 'doc-export', 'Export'), ('doc_tree', 'doc-tree', 'Tree')):
            api = docs + folder + '/api/useDoc%s.ts' % name
            put(self.root, api, "import { fetchAPI } from '@/api/fetchApi';\n\nexport async function getDoc%s(docId) "
                                "{\n  return fetchAPI(`documents/${docId}/%s/`);\n}\n" % (name, folder))
            hook = docs + folder + '/hook/use%s.tsx' % name           # a kind folder in the singular
            put(self.root, hook, "import { getDoc%s } from '../api/useDoc%s';\n\nexport function use%s(docId) "
                                 "{\n  return getDoc%s(docId);\n}\n" % (name, name, name, name))
            screen = docs + folder + '/components/Doc%s.tsx' % name
            put(self.root, screen, "import { use%s } from '../hook/use%s';\n\nexport const Doc%s = ({ docId }) "
                                   "=> {\n  return <div onClick={() => use%s(docId)}>%s</div>;\n};\n"
                % (name, name, name, name, name))
            features[cap] += [api, hook, screen]
        self.assertEqual(django_profile.feature_of(docs + 'doc-tree/hook/useTree.tsx'),
                         'frontend/src/features/docs/doc-tree')
        project = self.configure()
        caps = {s[0] for s in pipeline.bundle(project, 'frontend', 200_000)}
        # one request per sub-feature, the docs feature's own files in a request of their own
        self.assertLessEqual(set(features) | {'docs'}, caps)
        out = project.openspec('specs', 'frontend', '_bundle')
        for cap, files in features.items():
            with open(os.path.join(out, cap + '.md'), encoding='utf-8') as fh:
                text = fh.read()
            for rel in files:
                self.assertIn('`%s::' % rel, text)
            others = [r for c, fs in features.items() if c != cap for r in fs] + [docs + 'components/DocsGrid.tsx']
            self.assertFalse([r for r in others if '`%s::' % r in text], cap)

    def answer_drop_button(self, project, path):
        """The developer's answer to the drop button request, written at `path`."""
        with open(project.openspec('specs', 'frontend', '_bundle', 'dropbutton.map.json'), encoding='utf-8') as fh:
            anchors = json.load(fh)['anchors']
        number = next(n for n, k in anchors.items() if k.endswith('::DropButton'))
        put(self.root, path,
            'title: Drop button\npurpose: A button a user drops a file on.\nrequirements:\n'
            '  - name: A file is dropped\n    shall: When a user drops a file, the system SHALL hand it over.\n'
            '    status: assumed\n    code: [%s]\n    scenarios:\n'
            '      - [A file dropped, a page with the drop button, a user drops a file, the file is handed over]\n'
            % number)
        put(self.root, 'openspec/products/impress.md', '---\nid: product.impress\ntype: product\n'
                                                       'title: "impress"\nmodules: [frontend]\n---\n# impress\n')

    def assert_lower_keys(self):
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        ids = [n['id'] for n in graph['nodes'] if n.get('module') == 'frontend'
               and n['type'] in ('capability', 'requirement')]
        self.assertIn('frontend.dropbutton.001', ids)
        self.assertEqual(ids, [i.lower() for i in ids])

    # profiles.django.015
    def test_a_component_named_with_capitals(self):
        put(self.root, 'frontend/src/components/DropButton.tsx',
            "export const DropButton = ({ onDrop }) => {\n  return <button onClick={() => onDrop()}>Drop</button>;"
            "\n};\n")
        project = self.configure()
        caps = {s[0] for s in pipeline.bundle(project, 'frontend', 200_000)}
        # the former id in lower case, no separator inserted: answers written under it still match
        self.assertIn('dropbutton', caps)
        self.assertFalse([c for c in caps if c != c.lower()], caps)
        self.assertEqual([django_profile.cap_key(n) for n in ('AlertModal', 'alertmodal', 'usedate', '__init__')],
                         ['alertmodal', 'alertmodal', 'usedate', '__init__'])
        out = project.openspec('specs', 'frontend', '_bundle')
        # the developer collects its answer: the spec is written from it
        self.answer_drop_button(project, 'openspec/specs/frontend/dropbutton/spec.yml')
        for name in os.listdir(out):
            if name.endswith('.map.json') and name != 'dropbutton.map.json':
                os.remove(os.path.join(out, name))    # the other requests are not answered
        self.assertEqual([d[0] for d in pipeline.emit(project, 'frontend')], ['dropbutton'])
        with open(project.openspec('specs', 'frontend', 'dropbutton', 'spec.md'), encoding='utf-8') as fh:
            spec = fh.read()
        self.assertIn('id: cap.frontend.dropbutton', spec)
        self.assertIn('`frontend.dropbutton.001`', spec)
        self.assert_lower_keys()

    # profiles.django.015
    def test_an_answer_written_under_the_former_id(self):
        put(self.root, 'frontend/src/components/DropButton.tsx',
            "export const DropButton = ({ onDrop }) => {\n  return <button onClick={() => onDrop()}>Drop</button>;"
            "\n};\n")
        project = self.configure()
        import delegate
        self.assertEqual(pipeline.delegate_extraction(project, 'frontend', 200_000), 0)
        item = next(i for i in delegate._load(project)['extract-frontend']['items'] if i['id'] == 'dropbutton')
        # answered under the id the request had before its key was lowered: DropButton
        former = os.path.join(os.path.dirname(item['answer']), 'DropButton.yml')
        self.answer_drop_button(project, os.path.relpath(os.path.join(project.spec_root, former), self.root))
        # found under its id on a disk ignoring case, under the former id on the others
        found = item if delegate.answered(project, item) else django_profile.former_answer(project, item)
        self.assertTrue(os.path.samefile(os.path.join(project.spec_root, found['answer']),
                                         os.path.join(project.spec_root, former)))
        out = project.openspec('specs', 'frontend', '_bundle')
        for name in os.listdir(out):
            if name.endswith('.map.json') and name != 'dropbutton.map.json':
                os.remove(os.path.join(out, name))    # the other requests are not answered
        pipeline.collect_extraction(project, 'frontend')
        with open(project.openspec('specs', 'frontend', 'dropbutton', 'spec.md'), encoding='utf-8') as fh:
            self.assertIn('`frontend.dropbutton.001`', fh.read())
        self.assert_lower_keys()

    # profiles.django.015
    def test_a_capability_written_under_the_former_id(self):
        put(self.root, 'frontend/src/components/DropButton.tsx',
            "export const DropButton = ({ onDrop }) => {\n  return <button onClick={() => onDrop()}>Drop</button>;"
            "\n};\n")
        project = self.configure()
        pipeline.bundle(project, 'frontend', 200_000)
        # a spec answered under the former id keeps its folder, and so its history
        self.answer_drop_button(project, 'openspec/specs/frontend/DropButton/spec.yml')
        folder = django_profile.cap_dir(project, 'frontend', 'dropbutton')
        self.assertTrue(os.path.samefile(folder, project.openspec('specs', 'frontend', 'DropButton')))
        self.assertIn('dropbutton', [d[0] for d in pipeline.emit(project, 'frontend', ['dropbutton'])])
        with open(os.path.join(folder, 'spec.md'), encoding='utf-8') as fh:
            spec = fh.read()
        self.assertIn('id: cap.frontend.dropbutton', spec)
        self.assertIn('`frontend.dropbutton.001`', spec)

    # profiles.django.016
    def test_extracting_the_front_end_again(self):
        manage = 'frontend/src/features/docs/doc-management/'
        modal = manage + 'components/AlertModal.tsx'
        put(self.root, modal, "export const AlertModal = ({ onConfirm }) => {\n"
                              "  return <button onClick={() => onConfirm()}>Confirm</button>;\n};\n")
        put(self.root, manage + 'api/useRemoveDoc.ts',
            "import { fetchAPI } from '@/api/fetchApi';\n\nexport async function removeDoc(docId) "
            "{\n  return fetchAPI(`documents/${docId}/`, { method: 'DELETE' });\n}\n")
        project = self.configure()
        # extracted before, one request per file: its answer and the map of its request
        put(self.root, 'openspec/specs/frontend/alertmodal/spec.yml',
            'title: Alert modal\npurpose: A modal a user confirms.\nrequirements: []\n')
        put(self.root, 'openspec/specs/frontend/_bundle/alertmodal.map.json',
            json.dumps({'unit': 'frontend', 'cap': 'alertmodal', 'anchors': {'1': modal + '::AlertModal'}}))
        import delegate
        self.assertEqual(pipeline.delegate_extraction(project, 'frontend', 200_000), 0)
        items = delegate._load(project)['extract-frontend']['items']
        item = next(i for i in items if i['id'] == 'alertmodal')
        self.assertIn('doc_management', [i['id'] for i in items])
        out = project.openspec('specs', 'frontend', '_bundle')
        with open(os.path.join(out, 'doc_management.md'), encoding='utf-8') as fh:
            self.assertNotIn('`%s::' % modal, fh.read())   # not taken into the feature's request
        with open(os.path.join(out, 'alertmodal.map.json'), encoding='utf-8') as fh:
            number = next(n for n, k in json.load(fh)['anchors'].items() if k == modal + '::AlertModal')
        put(self.root, os.path.relpath(os.path.join(project.spec_root, item['answer']), self.root),
            'title: Alert modal\npurpose: A modal a user confirms.\nrequirements:\n'
            '  - name: An alert is confirmed\n    shall: When a user confirms an alert, the system SHALL go on.\n'
            '    status: assumed\n    code: [%s]\n    scenarios:\n'
            '      - [An alert confirmed, an alert shown, the user confirms it, the action goes on]\n' % number)
        for name in os.listdir(out):
            if name.endswith('.map.json') and name != 'alertmodal.map.json':
                os.remove(os.path.join(out, name))    # the other requests are not answered
        pipeline.collect_extraction(project, 'frontend')
        with open(project.openspec('specs', 'frontend', 'alertmodal', 'spec.md'), encoding='utf-8') as fh:
            spec = fh.read()
        self.assertIn('id: cap.frontend.alertmodal', spec)
        self.assertIn('`frontend.alertmodal.001`', spec)
        self.assertIn('`%s::AlertModal`' % modal, spec)

    # profiles.django.017
    def test_block_mappings_of_the_export(self):
        export = 'frontend/src/features/docs/doc-export/'
        put(self.root, export + 'api/useExport.ts',
            "import { fetchAPI } from '@/api/fetchApi';\n\nexport async function exportDoc(docId) "
            "{\n  return fetchAPI(`documents/${docId}/export/`);\n}\n")
        put(self.root, export + 'components/ModalExport.tsx',
            "import { exportDoc } from '../api/useExport';\n\nexport const ModalExport = ({ docId }) => {\n"
            "  return <button onClick={() => exportDoc(docId)}>Export</button>;\n};\n")
        mappings = [export + 'blocks-mapping/%s.tsx' % n for n in ('paragraphDocx', 'imageDocx', 'tablePdf')]
        for rel in mappings:
            name = rel.rsplit('/', 1)[-1][:-4]
            put(self.root, rel, "export const %s = (block) => {\n  return { type: block.type, text: block.text };"
                                "\n};\n" % name)
        groups = django_profile.feature_groups(mappings + [export + 'api/useExport.ts'])
        self.assertEqual(list(groups), ['doc_export'])
        project = self.configure()
        caps = {s[0] for s in pipeline.bundle(project, 'frontend', 200_000)}
        self.assertIn('doc_export', caps)
        self.assertNotIn('blocks_mapping', caps)
        with open(project.openspec('specs', 'frontend', '_bundle', 'doc_export.md'), encoding='utf-8') as fh:
            text = fh.read()
        for rel in mappings:
            self.assertIn('`%s::' % rel, text)

    # profiles.django.018
    def test_an_icon_folded_into_the_interface_feature(self):
        ui = 'frontend/src/features/ui/components/'
        put(self.root, ui + 'Icon.tsx', "export const Icon = ({ name }) => {\n  return <i onClick={() => show(name)}>"
                                        "{name}</i>;\n};\n")
        put(self.root, ui + 'Button.tsx', "export const Button = ({ onPress }) => {\n"
                                          "  return <button onClick={() => onPress()}>Go</button>;\n};\n")
        project = self.configure()

        def spec(cap, title, *reqs):
            text = ('---\nid: cap.frontend.%s\ntype: capability\nmodule: frontend\ntitle: "%s"\n---\n# %s\n\n'
                    '## Purpose\n\n%s of the interface.\n\n## Requirements\n' % (cap, title, title, title))
            for n, (name, symbol) in enumerate(reqs, 1):
                text += ('\n### Requirement: %s\n`frontend.%s.%03d` · **assumed** · ui\n\nWhen a user meets the %s, '
                         'the system SHALL show it.\n\n- Code: `%s%s.tsx::%s`\n\n#### Scenario: %s shown\n'
                         '- **GIVEN** a page\n- **WHEN** it opens\n- **THEN** the %s is shown\n'
                         % (name, cap, n, name.lower(), ui, symbol, symbol, name, name.lower()))
            put(self.root, 'openspec/specs/frontend/%s/spec.md' % cap, text)
        spec('ui', 'Interface', ('A button', 'Button'))
        # extracted per file before features were grouped: its spec, its answer and its request
        spec('icon', 'Icon', ('An icon', 'Icon'), ('A named icon', 'Icon'))
        put(self.root, 'openspec/specs/frontend/icon/spec.yml', 'title: Icon\nrequirements: []\n')
        put(self.root, 'openspec/specs/frontend/_bundle/icon.map.json',
            json.dumps({'unit': 'frontend', 'cap': 'icon', 'anchors': {'1': ui + 'Icon.tsx::Icon'}}))
        put(self.root, 'openspec/products/impress.md', '---\nid: product.impress\ntype: product\n'
                                                       'title: "impress"\nmodules: [frontend]\n---\n# impress\n')
        import validations
        validations.set_status(project, 'product.impress', ['frontend.icon.001', 'frontend.icon.002'],
                               'validated', by='Owner')
        self.assertEqual(django_profile.feature_cap(project, 'frontend', {ui + 'Icon.tsx'}), 'ui')

        ids, _changed, removed = django_profile.fold(project, 'frontend', 'icon')

        self.assertEqual(ids, {'frontend.icon.001': 'frontend.ui.002', 'frontend.icon.002': 'frontend.ui.003'})
        self.assertFalse(os.path.exists(project.openspec('specs', 'frontend', 'icon')))
        self.assertIn(project.openspec('specs', 'frontend', '_bundle', 'icon.map.json'), removed)
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        nodes = {n['id']: n for n in graph['nodes']}
        self.assertNotIn('cap.frontend.icon', nodes)
        for old, new in ids.items():
            self.assertNotIn(old, nodes)
            self.assertEqual(nodes[new]['capability'], 'cap.frontend.ui')
            self.assertEqual(nodes[new]['replaces'], [old])
            # the validation follows the requirement, on the same wording
            self.assertEqual(nodes[new]['validation'], {'product.impress': 'validated'})
        self.assertEqual(nodes['frontend.ui.002']['title'], 'An icon')
        self.assertEqual(nodes['frontend.ui.001']['title'], 'A button')
        # an id kept as replaced is never the id of another requirement
        path = project.openspec('specs', 'frontend', 'ui', 'spec.md')
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn('- Replaces: `frontend.icon.001`', text)
        put(self.root, 'openspec/specs/frontend/ui/spec.md', text.replace('`frontend.ui.001`', '`frontend.icon.001`'))
        self.assertTrue([e for e in build_graph.build(self.root)[1].errors if 'replaces frontend.icon.001' in e])

    def ui_spec(self, unit, cap, first, *names):
        """A spec of `cap` written for the files of the ui feature, its requirements
        numbered from `first`, one per component of `names`."""
        ui = 'frontend/src/features/ui/components/'
        text = ('---\nid: cap.%s.%s\ntype: capability\nmodule: %s\ntitle: "%s"\n---\n# %s\n\n'
                '## Purpose\n\nThe %s of the interface.\n\n## Requirements\n' % (unit, cap, unit, cap, cap, cap))
        for n, name in enumerate(names, first):
            put(self.root, ui + name + '.tsx', "export const %s = ({ onPress }) => {\n"
                                               "  return <button onClick={() => onPress()}>%s</button>;\n};\n"
                % (name, name))
            text += ('\n### Requirement: A %s\n`%s.%s.%03d` · **assumed** · ui\n\nWhen a user meets the %s, '
                     'the system SHALL show it.\n\n- Code: `%s%s.tsx::%s`\n\n#### Scenario: %s shown\n'
                     '- **GIVEN** a page\n- **WHEN** it opens\n- **THEN** the %s is shown\n'
                     % (name.lower(), unit, cap, n, name.lower(), ui, name, name, name, name.lower()))
        put(self.root, 'openspec/specs/%s/%s/spec.md' % (unit, cap), text)

    # profiles.django.019
    def test_looking_up_a_folded_id(self):
        import contextlib
        import io
        import graph_query
        import mcp_server
        put(self.root, 'openspec/config.yaml', 'profile: django\nunits:\n  core: [backend/core]\n'
                                               '  impress: [frontend]\n')
        project = sl.configure(self.root)
        put(self.root, 'openspec/products/impress.md', '---\nid: product.impress\ntype: product\n'
                                                       'title: "impress"\nmodules: [impress]\n---\n# impress\n')
        self.ui_spec('impress', 'ui', 13, 'Button')
        self.ui_spec('impress', 'icon', 1, 'Icon')
        ids, _changed, _removed = django_profile.fold(project, 'impress', 'icon', 'ui')
        self.assertEqual(ids, {'impress.icon.001': 'impress.ui.014'})
        graph, g = build_graph.build(self.root)
        self.assertEqual(g.errors, [])
        with open(project.openspec('graph.json'), 'w', encoding='utf-8') as fh:
            json.dump(graph, fh)
        # on the command line
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(graph_query.main(['--repo', self.root, 'show', 'impress.icon.001']), 0)
        self.assertIn('impress.icon.001 is replaced by impress.ui.014', out.getvalue())
        self.assertIn('"id": "impress.ui.014"', out.getvalue())
        # to an assistant, through the requirement tool
        found = mcp_server.SpecReader(project).requirement('impress.icon.001')
        self.assertEqual((found['id'], found['title'], found['replaces']),
                         ('impress.ui.014', 'A icon', 'impress.icon.001'))
        # an id never written is still unknown
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(graph_query.main(['--repo', self.root, 'show', 'impress.icon.009']), 1)

    # profiles.django.020
    def test_folds_proposed_after_an_extraction(self):
        import contextlib
        import io
        project = self.configure()
        # written per file before features were grouped
        self.ui_spec('frontend', 'icon', 1, 'Icon')
        self.ui_spec('frontend', 'button', 1, 'Button')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pipeline.bundle(project, 'frontend', 200_000)
        self.assertIn('written per file inside a feature, to fold (diloom fold frontend <capability>):\n'
                      '  button -> ui\n  icon -> ui\n', out.getvalue())
        self.assertEqual(dict(django_profile.fold_proposals(project, 'frontend')), {'button': 'ui', 'icon': 'ui'})
        # once the feature's capability holds them, nothing is left to fold
        for cap in ('icon', 'button'):
            os.remove(project.openspec('specs', 'frontend', cap, 'spec.md'))
        self.ui_spec('frontend', 'ui', 1, 'Icon', 'Button')
        self.assertEqual(dict(django_profile.fold_proposals(project, 'frontend')), {})

    # profiles.django.021
    def test_an_analytics_capability_proposed_for_a_fold(self):
        import contextlib
        import io
        feature = 'frontend/src/features/docs/doc-management/'
        put(self.root, feature + 'api/useDocs.ts', "export const useDocs = () => fetchAPI('documents/');\n")
        put(self.root, feature + 'components/DocAnalytics.tsx',
            "import { track } from '@/libs/analytics';\n\nexport const DocAnalytics = ({ doc }) => {\n"
            "  return <button onClick={() => track(doc.id)}>Views</button>;\n};\n")
        put(self.root, 'frontend/src/libs/analytics.ts', 'export function track(id) {}\n')
        put(self.root, 'openspec/products/impress.md', '---\nid: product.impress\ntype: product\n'
                                                       'title: "impress"\nmodules: [frontend]\n---\n# impress\n')
        project = self.configure()

        def spec(cap, title, anchor):
            put(self.root, 'openspec/specs/frontend/%s/spec.md' % cap,
                '---\nid: cap.frontend.%s\ntype: capability\nmodule: frontend\ntitle: "%s"\n---\n# %s\n\n'
                '## Purpose\n\n%s of a document.\n\n## Requirements\n\n### Requirement: %s\n'
                '`frontend.%s.001` · **assumed** · ui\n\nWhen a user opens a document, the system SHALL '
                'count it.\n\n- Code: `%s`\n\n#### Scenario: %s counted\n- **GIVEN** a document\n'
                '- **WHEN** it opens\n- **THEN** it is counted\n' % (cap, title, title, title, title, cap, anchor, title))
        spec('doc_management', 'Documents', feature + 'api/useDocs.ts::useDocs')
        # extracted per file: its spec cites the shared library, its request the feature's component
        spec('analytics', 'Analytics', 'frontend/src/libs/analytics.ts::track')
        put(self.root, 'openspec/specs/frontend/_bundle/analytics.map.json',
            json.dumps({'unit': 'frontend', 'cap': 'analytics',
                        'anchors': {'1': feature + 'components/DocAnalytics.tsx::DocAnalytics'}}))
        self.assertEqual(django_profile.fold_proposals(project, 'frontend').get('analytics'), 'doc_management')

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(django_profile.main_fold(['frontend', 'analytics', '--repo', self.root]), 0)

        self.assertFalse(os.path.exists(project.openspec('specs', 'frontend', 'analytics')))
        with open(project.openspec('specs', 'frontend', 'doc_management', 'spec.md'), encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn('`frontend.doc_management.002`', text)
        self.assertIn('- Replaces: `frontend.analytics.001`', text)
        self.assertEqual(build_graph.build(self.root)[1].errors, [])

    # profiles.django.009
    def test_a_preview_open_to_anyone(self):
        routes = self.routes(self.configure())
        public = sorted(n for n, s in routes.items() if s.info['public'])
        # the preview allows anyone; `health` names no permission, and a function view takes no
        # REST default; the invitations take the project default (IsAuthenticated)
        self.assertEqual(public, ['DocumentViewSet.preview', 'health'])
        self.assertEqual(routes['InvitationViewSet.create'].info['guards'], ['IsAuthenticated'])
        sheets = en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']
        self.assertEqual(sorted(e['key'].split('::')[1] for e in sheets if e['public']), public)

    def register(self, text, *views, **files):
        """Routes of the view sets of `text` (core/api/more.py), each on the router under
        its own name, by view set then action."""
        put(self.root, 'backend/core/api/more.py', text)
        for rel, body in files.items():
            put(self.root, 'backend/core/api/%s.py' % rel, body)
        lines = ''.join('router.register("%s", more.%s, basename="%s")\n' % (v.lower(), v, v.lower())
                        for v in views)
        put(self.root, 'backend/core/urls.py', CORE_URLS.replace(
            'from . import views\n', 'from . import views\nfrom core.api import more\n').replace(
            'document_related_router = ', lines + '\ndocument_related_router = '))
        routes = self.routes(self.configure())
        return {v: {n.split('.', 1)[1]: s for n, s in routes.items() if n.startswith(v + '.')} for v in views}

    # profiles.django.004
    def test_a_view_set_with_no_permission_of_its_own(self):
        routes = self.routes(self.configure())       # the project defaults to IsAuthenticated
        invitations = {n: s for n, s in routes.items() if n.startswith('InvitationViewSet.')}
        self.assertEqual(sorted(invitations), ['InvitationViewSet.create', 'InvitationViewSet.destroy',
                                               'InvitationViewSet.list'])
        for name, s in invitations.items():
            self.assertFalse(s.info['public'], name)
            self.assertEqual(s.info['guards'], ['IsAuthenticated'], name)

    # profiles.django.010
    def test_reading_open_writing_guarded(self):
        routes = self.register('''from rest_framework import permissions, viewsets


class NoteViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
''', 'NoteViewSet')['NoteViewSet']
        self.assertEqual(sorted(n for n, s in routes.items() if s.info['public']), ['list', 'retrieve'])
        for name in ('create', 'update', 'partial_update', 'destroy'):
            self.assertFalse(routes[name].info['public'], name)
            self.assertEqual(routes[name].info['guards'], ['IsAuthenticatedOrReadOnly'], name)
        facts = {f['subject']: f for f in declared.build(sl.PROJECT, 'core') if f.get('scope') == 'route'}
        self.assertTrue(facts['the route `GET /api/v1.0/noteviewset/`']['public'])
        self.assertIn('let signed-in users call the route `POST /api/v1.0/noteviewset/`',
                      facts['the route `POST /api/v1.0/noteviewset/`']['text'])

    # profiles.django.011
    def test_a_permission_that_always_says_yes(self):
        views = self.register('''from rest_framework import mixins, viewsets

from core.api.open_permissions import Everyone, EveryoneButObjects


class OpenViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                  viewsets.GenericViewSet):
    permission_classes = [Everyone]


class HalfOpenViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [EveryoneButObjects]
''', 'OpenViewSet', 'HalfOpenViewSet', open_permissions='''from rest_framework import permissions


class Everyone(permissions.BasePermission):
    def has_permission(self, request, view):
        """Anyone may come."""
        return True


class EveryoneButObjects(Everyone):
    def has_object_permission(self, request, view, obj):
        return obj.owner == request.user
''')
        routes = views['OpenViewSet']
        self.assertEqual(sorted(routes), ['create', 'list', 'retrieve'])
        for name, s in routes.items():
            self.assertTrue(s.info['public'], name)
            self.assertEqual(s.info['guards'], [], name)
        # a permission that grants only part of the requests, or one of the project beside it, still guards
        self.assertEqual(views['HalfOpenViewSet']['list'].info['guards'], ['EveryoneButObjects'])
        self.assertEqual(self.routes(sl.PROJECT)['DocumentAccessViewSet.create'].info['guards'],
                         ['AccessPermission'])

    # profiles.django.012
    def test_a_route_for_another_server(self):
        routes = self.register('''from rest_framework import decorators, viewsets
from rest_framework.response import Response

from core.api.authentication import ServerToServerAuthentication


class PartnerViewSet(viewsets.ViewSet):
    @decorators.action(detail=False, methods=["post"], url_path="create-for-owner", permission_classes=[],
                       authentication_classes=[ServerToServerAuthentication])
    def create_for_owner(self, request):
        return Response(status=201)

    @decorators.action(detail=False, methods=["get"], permission_classes=[])
    def ping(self, request):
        return Response({})
''', 'PartnerViewSet', authentication='''from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class ServerToServerAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get("Authorization")
        if not header:
            raise AuthenticationFailed("Authorization header is missing.")
        if header != "Bearer partner-token":
            raise AuthenticationFailed("Invalid server-to-server token.")
        return (None, header)
''')['PartnerViewSet']
        partner = routes['create_for_owner']
        self.assertFalse(partner.info['public'])
        self.assertEqual(partner.info['guards'], ['ServerToServerAuthentication'])
        self.assertTrue(routes['ping'].info['public'])        # no permission, no authentication of its own
        entries = {e['key'].split('::')[1]: e for e in en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']}
        self.assertFalse(entries['PartnerViewSet.create_for_owner']['public'])
        self.assertEqual(entries['PartnerViewSet.create_for_owner']['guard_evidence'], 'ServerToServerAuthentication')


# A project shaped like La Suite Docs (Django REST + Next.js): settings in
# django-configurations classes, written for Python 3.14 (`except A, B:`); a root URL
# configuration extended under conditions and reassigned; routers nested under a
# document and under a thread; management commands and Celery tasks; a collaboration
# server, a conversion service and load tests beside the apps.

DOCS_SETTINGS = '''import json

from configurations import Configuration, values


def get_release():
    try:
        with open("version.json", encoding="utf8") as version:
            return json.load(version)["version"]
    except FileNotFoundError, KeyError:
        return "NA"


class Base(Configuration):
    """The base configuration every environment inherits from."""

    DEBUG = False
    API_VERSION = "v1.0"
    ROOT_URLCONF = "impress.urls"
    WSGI_APPLICATION = "impress.wsgi.application"
    MIDDLEWARE = [
        "django.middleware.security.SecurityMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
    ]
    REST_FRAMEWORK = {
        "DEFAULT_AUTHENTICATION_CLASSES": ("core.authentication.backends.SessionAuthentication",),
        "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
        "PAGE_SIZE": 20,
    }
    PROMETHEUS_METRICS_ENABLED = values.BooleanValue(False, environ_name="PROMETHEUS_METRICS_ENABLED")
    USE_SWAGGER = False


class Development(Base):
    DEBUG = True
    ALLOWED_HOSTS = ["*"]
    USE_SWAGGER = True


class Test(Base):
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


class Production(Base):
    SECURE_SSL_REDIRECT = True
'''

DOCS_ROOT_URLS = '''"""URL configuration for the impress project"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path, re_path

from drf_spectacular.views import SpectacularJSONAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]

if settings.PROMETHEUS_METRICS_ENABLED:
    from core.metrics import metrics_view

    urlpatterns += [path("metrics", metrics_view, name="prometheus-metrics")]

if settings.DEBUG:
    urlpatterns = (
        urlpatterns
        + staticfiles_urlpatterns()
        + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    )

if settings.USE_SWAGGER or settings.DEBUG:
    urlpatterns += [
        path(
            f"api/{settings.API_VERSION}/swagger.json",
            SpectacularJSONAPIView.as_view(api_version=settings.API_VERSION, urlconf="core.urls"),
            name="client-api-schema",
        ),
        path(f"api/{settings.API_VERSION}/swagger/", SpectacularSwaggerView.as_view(url_name="client-api-schema")),
    ]
'''

DOCS_CORE_URLS = '''"""URL configuration for the core app."""

from django.conf import settings
from django.urls import include, path, re_path

from lasuite.oidc_login.urls import urlpatterns as oidc_urls
from rest_framework.routers import DefaultRouter

from core.api import viewsets

router = DefaultRouter()
router.register("documents", viewsets.DocumentViewSet, basename="documents")
router.register("users", viewsets.UserViewSet, basename="users")

document_related_router = DefaultRouter()
document_related_router.register("accesses", viewsets.DocumentAccessViewSet, basename="document_accesses")
document_related_router.register("invitations", viewsets.InvitationViewset, basename="invitations")
document_related_router.register("threads", viewsets.ThreadViewSet, basename="threads")
document_related_router.register("ask-for-access", viewsets.DocumentAskForAccessViewSet, basename="ask_for_access")

thread_related_router = DefaultRouter()
thread_related_router.register("comments", viewsets.CommentViewSet, basename="comments")

urlpatterns = [
    path(
        f"api/{settings.API_VERSION}/",
        include(
            [
                *router.urls,
                *oidc_urls,
                re_path(
                    r"^documents/(?P<resource_id>[0-9a-z-]*)/",
                    include(document_related_router.urls),
                ),
                re_path(
                    r"^documents/(?P<resource_id>[0-9a-z-]*)/threads/(?P<thread_id>[0-9a-z-]*)/",
                    include(thread_related_router.urls),
                ),
            ]
        ),
    ),
    path(f"api/{settings.API_VERSION}/config/", viewsets.ConfigView.as_view()),
]
'''

DOCS_VIEWSETS = '''from rest_framework import decorators, mixins, permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from core import models
from core.api import permissions as core_permissions
from core.api import serializers


class DocumentViewSet(viewsets.ModelViewSet):
    queryset = models.Document.objects.all()
    serializer_class = serializers.DocumentSerializer
    permission_classes = [core_permissions.DocumentPermission]

    @decorators.action(detail=False, methods=["post"], permission_classes=[], url_path="create-for-owner")
    def create_for_owner(self, request):
        return Response(status=201)

    @decorators.action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        return Response(status=201)

    @decorators.action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def favorite_list(self, request):
        return Response([])


class UserViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    queryset = models.User.objects.all()
    serializer_class = serializers.UserSerializer
    permission_classes = [core_permissions.IsSelf]

    @decorators.action(detail=False, methods=["get"], url_path="me", permission_classes=[permissions.IsAuthenticated])
    def get_me(self, request):
        return Response({})


class DocumentAccessViewSet(mixins.CreateModelMixin, mixins.DestroyModelMixin, mixins.ListModelMixin,
                            mixins.UpdateModelMixin, viewsets.GenericViewSet):
    queryset = models.DocumentAccess.objects.all()
    serializer_class = serializers.DocumentAccessSerializer
    permission_classes = [core_permissions.ResourceAccessPermission]


class InvitationViewset(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.DestroyModelMixin,
                        viewsets.GenericViewSet):
    lookup_field = "id"
    queryset = models.Invitation.objects.all()
    serializer_class = serializers.InvitationSerializer
    permission_classes = [core_permissions.CanCreateInvitationPermission]


class ThreadViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.DestroyModelMixin,
                    viewsets.GenericViewSet):
    queryset = models.Thread.objects.all()
    serializer_class = serializers.ThreadSerializer
    permission_classes = [core_permissions.CommentPermission]

    @decorators.action(detail=True, methods=["post"])
    def resolve(self, request, *args, **kwargs):
        return Response(status=204)


class CommentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = models.Comment.objects.all()
    serializer_class = serializers.CommentSerializer
    permission_classes = [core_permissions.CommentPermission]


class DocumentAskForAccessViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    lookup_field = "id"
    queryset = models.DocumentAskForAccess.objects.all()
    serializer_class = serializers.DocumentAskForAccessSerializer
    permission_classes = [permissions.IsAuthenticated, core_permissions.ResourceWithAccessPermission]

    @decorators.action(detail=True, methods=["post"])
    def accept(self, request, *args, **kwargs):
        return Response(status=204)


class ConfigView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({})
'''

DOCS_PERMISSIONS = '''from rest_framework import permissions


class DocumentPermission(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.get_abilities(request.user).get(view.action, False)


class IsSelf(permissions.IsAuthenticated):
    def has_object_permission(self, request, view, obj):
        return obj == request.user


class ResourceAccessPermission(permissions.IsAuthenticated):
    pass


class CanCreateInvitationPermission(permissions.BasePermission):
    pass


class CommentPermission(permissions.BasePermission):
    pass


class ResourceWithAccessPermission(permissions.BasePermission):
    pass
'''

DOCS_MODELS = '''from django.db import models


class User(models.Model):
    email = models.EmailField(unique=True)


class Document(models.Model):
    title = models.CharField(max_length=255)

    def get_abilities(self, user):
        try:
            return {"retrieve": user.is_authenticated}
        except AttributeError, KeyError:
            return {}


class DocumentAccess(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    user = models.ForeignKey(User, null=True, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "document"], name="unique_document_user"),
        ]


class Invitation(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)


class Thread(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)


class Comment(models.Model):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE)


class DocumentAskForAccess(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
'''

DOCS_COMMAND = '''from django.core.management.base import BaseCommand

from core import models


class Command(BaseCommand):
    help = "Purge the documents deleted long ago"

    def handle(self, *args, **options):
        for user in models.User.objects.all():
            if not user.is_authenticated:
                continue
            models.Document.objects.filter(creator=user).delete()
'''

DOCS_TASK = '''from celery import shared_task

from core import models


@shared_task
def send_reminder_task(user_id):
    user = models.User.objects.get(pk=user_id)
    if user.is_authenticated and user.is_staff:
        models.Document.objects.filter(creator=user).update(reminded=True)
'''


class TestDjangoLaSuiteDocs(unittest.TestCase):
    """The cases a run on La Suite Docs left open: no route found, so no guard and no link."""

    def setUp(self):
        self.previous = sl.PROJECT
        self.cache = os.environ.get('DILOOM_CACHE')
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['DILOOM_CACHE'] = os.path.join(self.tmp.name, 'cache')
        self.root = root = os.path.join(self.tmp.name, 'docs')
        back = 'src/backend/'
        put(root, back + 'pyproject.toml', '[project]\nname = "impress"\ndependencies = ["django==5.2", '
                                           '"django-configurations==2.5", "djangorestframework==3.16"]\n')
        put(root, back + 'manage.py', 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", '
                                      '"impress.settings")\nos.environ.setdefault("DJANGO_CONFIGURATION", '
                                      '"Development")\n')
        put(root, back + 'impress/__init__.py', '')
        put(root, back + 'impress/settings.py', DOCS_SETTINGS)
        put(root, back + 'impress/urls.py', DOCS_ROOT_URLS)
        put(root, back + 'impress/wsgi.py', '')
        put(root, back + 'impress/celery_app.py', 'from celery import Celery\n\napp = Celery("impress")\n')
        put(root, back + 'core/__init__.py', '')
        put(root, back + 'core/apps.py', 'from django.apps import AppConfig\n\n\nclass CoreConfig(AppConfig):\n'
                                         '    name = "core"\n')
        put(root, back + 'core/urls.py', DOCS_CORE_URLS)
        put(root, back + 'core/models.py', DOCS_MODELS)
        put(root, back + 'core/metrics.py', 'from django.http import HttpResponse\n\n\n'
                                            'def metrics_view(request):\n    return HttpResponse("")\n')
        put(root, back + 'core/api/__init__.py', '')
        put(root, back + 'core/api/viewsets.py', DOCS_VIEWSETS)
        put(root, back + 'core/api/permissions.py', DOCS_PERMISSIONS)
        put(root, back + 'core/api/serializers.py', 'from rest_framework import serializers\n')
        put(root, back + 'core/management/__init__.py', '')
        put(root, back + 'core/management/commands/__init__.py', '')
        put(root, back + 'core/management/commands/clean_documents.py', DOCS_COMMAND)
        put(root, back + 'core/tasks/__init__.py', '')
        put(root, back + 'core/tasks/mail.py', DOCS_TASK)
        put(root, back + 'core/tests/__init__.py', '')
        put(root, back + 'core/tests/test_api_documents.py', 'def test_api_documents_list():\n'
                                                             '    assert "/api/v1.0/documents/"\n')
        # a Django app seeding data for the load tests, and the load test packages
        put(root, back + 'loadtest/__init__.py', '')
        put(root, back + 'loadtest/apps.py', 'from django.apps import AppConfig\n\n\nclass LoadtestConfig(AppConfig):\n'
                                             '    name = "loadtest"\n')
        put(root, back + 'loadtest/management/commands/seed.py', 'def handle():\n    pass\n')
        put(root, 'src/loadtest/canary/package.json', '{"name": "docs-loadtest-canary", "scripts": '
                                                      '{"start": "node dist/index.js"}, "dependencies": '
                                                      '{"playwright": "1.65.0", "prom-client": "15.1.3"}}')
        put(root, 'src/loadtest/canary/src/index.ts', 'export async function openDocument() {}\n')
        put(root, 'src/loadtest/swarm/package.json', '{"name": "swarm", "dependencies": {"ws": "8.0.0"}}')
        put(root, 'src/loadtest/swarm/src/index.ts', 'export function swarm() {}\n')
        # the front end, its browser tests, a collaboration server and a conversion service
        put(root, 'src/frontend/package.json', '{"name": "impress", "private": true, "workspaces": '
                                               '{"packages": ["apps/*", "packages/*", "servers/*"]}}')
        put(root, 'src/frontend/apps/impress/package.json', '{"name": "app-impress", "dependencies": '
                                                            '{"next": "15.5.0", "react": "19.3.1"}}')
        put(root, 'src/frontend/apps/impress/src/api/fetchApi.ts', FETCH)
        put(root, 'src/frontend/apps/e2e/package.json', '{"name": "app-e2e", "devDependencies": '
                                                        '{"@playwright/test": "1.65.0"}}')
        put(root, 'src/frontend/apps/e2e/__tests__/app-impress/doc-share.spec.ts', E2E)
        put(root, 'src/frontend/servers/y-provider/package.json',
            '{"name": "server-y-provider", "scripts": {"start": "node ./dist/start-server.js"}, '
            '"dependencies": {"express": "5.3.0", "@blocknote/server-util": "0.57.0"}}')
        put(root, 'src/frontend/servers/y-provider/src/handlers/convertHandler.ts',
            'export const convertHandler = async (req, res) => { res.send(req.body); };\n')
        put(root, 'src/frontend/packages/i18n/package.json', '{"name": "packages-i18n", "scripts": '
                                                             '{"extract-translation": "node extract.js"}}')
        put(root, 'src/yhub-server/package.json', '{"name": "yhub-server", "scripts": {"start": '
                                                  '"node --import ./dist/sentry.js dist/server.js"}, '
                                                  '"dependencies": {"@y/hub": "0.10.1", "jose": "6.2.16"}}')
        put(root, 'src/yhub-server/src/server.ts', 'export function start() {}\n')
        put(root, 'src/mail/package.json', '{"name": "mail_mjml", "dependencies": {"mjml": "5.4.1"}}')

    def tearDown(self):
        sl.PROJECT = self.previous
        if self.cache is None:
            os.environ.pop('DILOOM_CACHE', None)
        else:
            os.environ['DILOOM_CACHE'] = self.cache
        self.tmp.cleanup()

    def configure(self):
        units, _sizes = django_profile.propose_units(self.root)
        lines = ['profile: django', 'units:'] + ['  %s: [%s]' % (u, ', '.join(p)) for u, p in units.items()]
        put(self.root, 'openspec/config.yaml', '\n'.join(lines) + '\n')
        return sl.configure(self.root)

    def routes(self, project, unit='core'):
        return {s.name: s for s in sl.module_symbols(project.code_root, unit) if s.kind == 'route'}

    # profiles.django.003, profiles.django.004: settings in a Configuration class
    def test_settings_declared_in_configuration_classes(self):
        settings = django_profile._Code(self.root).settings
        self.assertEqual(settings['root'], 'impress.urls')
        self.assertEqual(settings['default_permissions'], ['IsAuthenticated'])
        self.assertEqual(settings['consts']['API_VERSION'], 'v1.0')
        self.assertIn('AuthenticationMiddleware', settings['middleware'])
        # a module written for Python 3.14 (`except A, B:`) is read, its lines kept
        tree = sl.parse_module(DOCS_SETTINGS)
        handler = [n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)][0]
        self.assertEqual((handler.lineno, ast.unparse(handler.type)), (10, '(FileNotFoundError, KeyError)'))
        symbols = sl.parse_python('core/models.py', DOCS_MODELS)
        self.assertIn('Document.get_abilities', [s.name for s in symbols])

    # profiles.django.003: a root URL configuration extended and reassigned
    def test_a_root_url_configuration_extended_under_conditions(self):
        routes = self.routes(self.configure())
        got = {n: (s.info['verb'].upper(), s.info['uri']) for n, s in routes.items()}
        expected = {
            'DocumentViewSet.list': ('GET', '/api/v1.0/documents/'),
            'DocumentViewSet.duplicate': ('POST', '/api/v1.0/documents/{pk}/duplicate/'),
            'DocumentViewSet.create_for_owner': ('POST', '/api/v1.0/documents/create-for-owner/'),
            'UserViewSet.get_me': ('GET', '/api/v1.0/users/me/'),
            'DocumentAccessViewSet.create': ('POST', '/api/v1.0/documents/{resource_id}/accesses/'),
            'InvitationViewset.destroy': ('DELETE', '/api/v1.0/documents/{resource_id}/invitations/{id}/'),
            'ThreadViewSet.resolve': ('POST', '/api/v1.0/documents/{resource_id}/threads/{pk}/resolve/'),
            'DocumentAskForAccessViewSet.accept':
                ('POST', '/api/v1.0/documents/{resource_id}/ask-for-access/{id}/accept/'),
            'CommentViewSet.create': ('POST', '/api/v1.0/documents/{resource_id}/threads/{thread_id}/comments/'),
            'ConfigView.get': ('GET', '/api/v1.0/config/'),
        }
        for name, route in expected.items():
            self.assertEqual(got.get(name), route, name)
        # added by a `+=` under a condition, kept through `urlpatterns = (urlpatterns + static(...))`
        self.assertEqual(got.get('metrics_view'), ('ANY', '/metrics'))
        self.assertGreaterEqual(len(routes), 30)

    # profiles.django.004, profiles.django.009: most guarded, a handful public
    def test_the_routes_of_the_api_are_guarded(self):
        routes = self.routes(self.configure())
        public = sorted(n for n, s in routes.items() if s.info['public'])
        # the configuration (AllowAny), an action with no permission class, a function view
        self.assertEqual(public, ['ConfigView.get', 'DocumentViewSet.create_for_owner', 'metrics_view'])
        self.assertGreater(len(routes) - len(public), 25)
        self.assertEqual(routes['DocumentViewSet.retrieve'].info['guards'], ['DocumentPermission'])
        self.assertEqual(routes['CommentViewSet.create'].info['guards'], ['CommentPermission'])
        self.assertEqual(routes['UserViewSet.get_me'].info['guards'], ['IsAuthenticated'])
        entries = {e['key'].split('::')[1]: e for e in en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']}
        self.assertEqual(entries['DocumentViewSet.duplicate']['guard'], 'route')
        self.assertEqual(entries['DocumentViewSet.duplicate']['guard_evidence'], 'DocumentPermission')

    # profiles.django.004: management commands and Celery tasks are no routes
    def test_commands_and_tasks_take_no_guard_from_their_text(self):
        self.configure()
        entries = {e['key']: e for e in en.build(sl.PROJECT, 'core', use_semgrep=False)['entries']}
        command = entries['src/backend/core/management/commands/clean_documents.py::Command.handle']
        task = entries['src/backend/core/tasks/mail.py::send_reminder_task']
        for entry in (command, task):
            self.assertEqual(entry['guard'], 'none', entry['key'])
            self.assertIsNone(entry['guard_evidence'], entry['key'])
            self.assertIsNone(entry['route'], entry['key'])
            self.assertFalse(entry['public'], entry['key'])

    # profiles.django.002: services are units, load tests are none
    def test_units_of_a_project_with_services_and_load_tests(self):
        units, _sizes = django_profile.propose_units(self.root)
        self.assertEqual(dict(units), {
            'core': ['src/backend/core'],
            'impress': ['src/frontend/apps/impress', 'src/frontend/apps/e2e'],
            'y_provider': ['src/frontend/servers/y-provider'],
            'yhub_server': ['src/yhub-server'],
        })


if __name__ == '__main__':
    unittest.main()
