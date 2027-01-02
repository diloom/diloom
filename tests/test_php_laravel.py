"""PHP / Laravel adapter (needs tree-sitter and tree-sitter-php)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'diloom'))
try:
    import php_laravel
except ImportError:  # pragma: no cover
    php_laravel = None

MODEL = b'''<?php
namespace App\\Models;
class Annonce extends Model {
    protected $fillable = ['titre'];
    /** The listing's photos. */
    public function photos() { return $this->hasMany(Photo::class); }
    public function scopePubliees($q) { return $q->where('etat', 'publiee'); }
}
'''
LIVEWIRE = b'''<?php
class ListeAnnonces extends Component {
    public array $choix = [];
    #[Locked] public int $page = 1;
    public function basculer(string $cle): void { $this->choix[] = $cle; }
    public function updatedChoix(): void { $this->page = 1; }
    public function render() { return view('x'); }
}
'''
ROUTES = b'''<?php
Route::get('/annonces/{id}', [FicheController::class, 'show'])->name('fiche');
Route::middleware(['auth'])->group(function () {
    Route::post('/favoris', [FavorisController::class, 'store']);
});
Route::localisee('connexion', ['*' => '/espace-client/'], PageAVenirController::class);
'''


@unittest.skipIf(php_laravel is None, 'tree-sitter-php not installed')
class TestPhpLaravel(unittest.TestCase):

    def kinds(self, path, src, is_test=False):
        return {s.name: s.kind for s in php_laravel.parse_php(path, src, is_test)}

    def test_eloquent_model(self):
        k = self.kinds('app/Models/Annonce.php', MODEL)
        self.assertEqual(k['Annonce.$fillable'], 'model_attr')
        self.assertEqual(k['Annonce.photos'], 'relation')
        self.assertEqual(k['Annonce.scopePubliees'], 'scope')

    def test_livewire_entry_points(self):
        k = self.kinds('app/Livewire/ListeAnnonces.php', LIVEWIRE)
        self.assertEqual(k['ListeAnnonces.basculer'], 'livewire_action')
        self.assertEqual(k['ListeAnnonces.updatedChoix'], 'livewire_hook')
        self.assertEqual(k['ListeAnnonces.render'], 'method')
        self.assertEqual(k['ListeAnnonces.$choix'], 'livewire_prop')

    def test_routes_with_group_middleware_and_macro(self):
        syms = php_laravel.parse_php('routes/web.php', ROUTES)
        routes = {s.name: s for s in syms if s.kind == 'route'}
        self.assertIn('GET /annonces/{id} (fiche)', routes)
        post = next(s for n, s in routes.items() if n.startswith('POST /favoris'))
        self.assertIn("['auth']", post.info['middleware'])
        self.assertTrue(any(n.startswith('LOCALISEE') for n in routes))

    def test_a_route_name_written_on_its_own_line(self):
        src = b"<?php\nRoute::get('notices', [NoticeController::class, 'index'])->name(\n    'notices.index',\n);\n"
        route, = [s for s in php_laravel.parse_php('routes/web.php', src) if s.kind == 'route']
        self.assertEqual((route.name, route.info['name']), ('GET notices (notices.index)', 'notices.index'))

    def test_comment_is_not_behaviour(self):
        a = {s.name: s.norm for s in php_laravel.parse_php('app/Models/A.php', MODEL)}
        b = {s.name: s.norm for s in php_laravel.parse_php(
            'app/Models/A.php', MODEL.replace(b"The listing's photos.", b'Photos.'))}
        self.assertEqual(a['Annonce.photos'], b['Annonce.photos'])
        c = {s.name: s.norm for s in php_laravel.parse_php(
            'app/Models/A.php', MODEL.replace(b"'publiee'", b"'archivee'"))}
        self.assertNotEqual(a['Annonce.scopePubliees'], c['Annonce.scopePubliees'])


if __name__ == '__main__':
    unittest.main()


@unittest.skipIf(php_laravel is None, 'tree-sitter-php not installed')
class TestPestNames(unittest.TestCase):

    def test_escaped_apostrophe_keeps_the_full_name(self):
        src = b"<?php\nit('redirige l\\'ancienne adresse', function () { expect(1)->toBe(1); });\ntest()->get('/');\n"
        names = [s.name for s in php_laravel.parse_php('tests/Feature/XTest.php', src, is_test=True)
                 if s.kind == 'test']
        self.assertEqual(names, ["redirige l'ancienne adresse"])


@unittest.skipIf(php_laravel is None, 'tree-sitter-php not installed')
class TestLivewireHierarchy(unittest.TestCase):

    def test_component_through_project_base_class(self):
        import tempfile

        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, 'app', 'Livewire', 'Roles'))
            with open(os.path.join(root, 'app', 'Livewire', 'PbComponent.php'), 'w') as fh:
                fh.write('<?php\nnamespace App\\Livewire;\nuse Livewire\\Component;\n'
                         'abstract class PbComponent extends Component {}\n')
            src = ('<?php\nnamespace App\\Livewire\\Roles;\nuse App\\Livewire\\PbComponent;\n'
                   'class EditPermissions extends PbComponent {\n'
                   '    public $selected = [];\n'
                   '    public function save() { return 1; }\n}\n')
            with open(os.path.join(root, 'app', 'Livewire', 'Roles', 'EditPermissions.php'), 'w') as fh:
                fh.write(src)
            php_laravel.load_hierarchy(root)
            kinds = {s.name: s.kind for s in php_laravel.parse_php(
                'app/Livewire/Roles/EditPermissions.php', src)}
            self.assertEqual(kinds['EditPermissions.save'], 'livewire_action')
            self.assertEqual(kinds['EditPermissions.$selected'], 'livewire_prop')
