"""The routes of a Spring application and who may call them (diloom/behaviour_spring.py)."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'diloom')]
import behaviour                # noqa: E402
import behaviour_spring         # noqa: E402
import languages                # noqa: E402

POM = '<project><dependency><groupId>org.springframework.boot</groupId>%s</dependency></project>\n'
ORDERS = '''package shop;
@RestController
@RequestMapping("/api/orders")
public class OrderController {
  static final String ONE = "/{id}";
  @GetMapping
  public List<Order> all() { return repo.findAll(); }
  @PreAuthorize("hasRole('ADMIN')")
  @DeleteMapping(ONE)
  public void delete(@PathVariable Long id) { repo.delete(id); }
  @RequestMapping(value = {"/a", ONE + "/b"}, method = {RequestMethod.PUT, RequestMethod.POST})
  public void many() { }
}
'''
SECURITY = '''package shop;
class Security {
  static final String[] OPEN = {"/api/public/**", "/login"};
  @Bean SecurityFilterChain chain(HttpSecurity http) throws Exception {
    http.csrf(c -> c.disable()).authorizeHttpRequests(a -> a
        .requestMatchers(OPEN).permitAll()
        .requestMatchers(HttpMethod.GET, "/api/orders/**").hasAnyRole("USER")
        .requestMatchers(new AntPathRequestMatcher("/api/stock/*")).hasAuthority("STOCK")
        .anyRequest().authenticated());
    return http.build();
  }
}
'''


@unittest.skipUnless(languages.ready('java'), 'pip install "diloom[languages]" && diloom languages --get java')
class SpringTest(unittest.TestCase):

    def routes(self, files):
        app = behaviour_spring.Spring({k: v for k, v in files.items() if k.endswith('.java')},
                                      {k: v for k, v in files.items() if not k.endswith('.java')})
        return {'%s %s' % (r['verb'], r['path']): r for r in app.routes()}

    def test_paths_and_verbs(self):
        """review.behaviour.016: the path of the class, constants, several paths and verbs"""
        self.assertEqual(sorted(self.routes({'a/OrderController.java': ORDERS})), [
            'DELETE /api/orders/{id}', 'GET /api/orders', 'POST /api/orders/a', 'POST /api/orders/{id}/b', 'PUT /api/orders/a', 'PUT /api/orders/{id}/b'])

    def test_annotations(self):
        """review.behaviour.016: of the method before those of the class, of the project, and what opens"""
        code = '''@RestController @PreAuthorize("isAuthenticated()") class A {
  @GetMapping("/a") void a() {}
  @PreAuthorize( value = "hasAnyRole('X')" ) @GetMapping("/b") void b() {}
  @PermitAll @GetMapping("/c") void c() {}
  @PreAuthorize("permitAll()") @GetMapping("/d") void d() {}
  @IsAdmin @Operation(summary = "login") @GetMapping("/e") void e() {}
  @Audited @GetMapping("/f") void f() {}
}
@FeignClient("x") @RestController interface Remote { @GetMapping("/remote") void r(); }
class Plain { @GetMapping("/plain") void p() {} }
'''
        r = self.routes({'A.java': code, 'IsAdmin.java': '@PreAuthorize("hasRole(\'ADMIN\')") public @interface IsAdmin {}'})
        whole = 'PreAuthorize("isAuthenticated()")'
        self.assertEqual({k: v['guards'] for k, v in r.items()}, {
            'GET /a': [whole], 'GET /b': ['PreAuthorize("hasRole(\'X\')")'], 'GET /c': [], 'GET /d': [], 'GET /e': ['IsAdmin', whole], 'GET /f': [whole]})
        self.assertTrue(r['GET /c']['public'] and r['GET /d']['public'])
        self.assertEqual(r['GET /f']['wraps'], ['Audited'])

    def test_written_on_an_interface_or_a_parent(self):
        """review.behaviour.016"""
        files = {'Api.java': '@RequestMapping("/v1") interface Api { @GetMapping("/x") String x(int a); }',
                 'Base.java': 'abstract class Base<T> { @Secured("R") @PostMapping("/save") void save(T t) {} @GetMapping("/list") void list() {} }',
                 'C.java': '@RestController class C extends Base<Long> implements Api { public String x(int a) { return ""; } public void list() {} }'}
        r = self.routes(files)
        self.assertEqual({k: (v['file'], v['guards']) for k, v in r.items()}, {
            'GET /v1/x': ('C.java', []), 'POST /v1/save': ('C.java', ['Secured("R")']), 'GET /v1/list': ('C.java', [])})

    def test_the_rules_of_the_application(self):
        """review.behaviour.017: the first rule that takes the path and the verb answers"""
        more = '@RestController class B { @GetMapping("/api/public/news") void n() {} @GetMapping("/api/stock/{id}") void s() {} @GetMapping("/login") void l() {} }'
        r = self.routes({'OrderController.java': ORDERS, 'Security.java': SECURITY, 'B.java': more})
        self.assertEqual(r['GET /api/orders']['guards'], ['hasRole("USER")'])
        self.assertEqual(r['PUT /api/orders/a']['guards'], ['authenticated()'])
        self.assertEqual(r['DELETE /api/orders/{id}']['guards'], ['PreAuthorize("hasRole(\'ADMIN\')")', 'authenticated()'])
        self.assertEqual(r['GET /api/stock/{id}']['guards'], ['hasAuthority("STOCK")'])
        self.assertEqual([(r[k]['guards'], r[k]['public']) for k in ('GET /api/public/news', 'GET /login')], [([], True)] * 2)

    def test_a_rule_under_a_condition(self):
        """review.behaviour.017: neither taken for a guard nor for an opening"""
        code = SECURITY.replace('    return http.build', '    if (dev) { http.authorizeHttpRequests(a -> a.requestMatchers("/x").permitAll()); }\n    return http.build')
        code = code.replace('        .anyRequest().authenticated()', '        .requestMatchers(urls()).permitAll()\n        .anyRequest().authenticated()')
        r = self.routes({'OrderController.java': ORDERS, 'Security.java': code})
        self.assertEqual((r['PUT /api/orders/a']['guards'], r['PUT /api/orders/a']['unsure']), (['authenticated()'], ['requestMatchers(urls())']))
        only = 'class S { SecurityFilterChain c(HttpSecurity http) { if (on) { http.authorizeRequests().anyRequest().authenticated(); } return http.build(); } }'
        r = self.routes({'OrderController.java': ORDERS, 'S.java': only})
        self.assertEqual((r['GET /api/orders']['guards'], r['GET /api/orders']['unsure']), ([], ['anyRequest()']))

    def test_the_chain_of_its_module(self):
        """review.behaviour.017: its own, else that of the module it uses; a chain only for some paths; what is ignored"""
        one = '@RestController class A { @GetMapping("/a") void a() {} @GetMapping("/api/b") void b() {} }'
        chain = 'class S { SecurityFilterChain c(HttpSecurity http) { http%s.authorizeRequests().anyRequest().%s; return http.build(); } }'
        r = {}
        for folder, pom in (('web', ''), ('uses', '<artifactId>safe</artifactId>'), ('apart', '')):
            files = {folder + '/A.java': one, folder + '/pom.xml': POM % pom, 'safe/pom.xml': POM % '', 'safe/S.java': chain % ('', 'authenticated()'),
                     'web/pom.xml': POM % '', 'web/S.java': chain % ('.securityMatcher("/api/**")', 'hasRole("WEB")')}
            r[folder] = {k: v['guards'] for k, v in self.routes(files).items()}
        self.assertEqual(r['web'], {'GET /a': [], 'GET /api/b': ['hasRole("WEB")']})
        self.assertEqual(r['uses'], {'GET /a': ['authenticated()'], 'GET /api/b': ['authenticated()']})
        self.assertEqual(r['apart'], {'GET /a': [], 'GET /api/b': []})
        ignored = 'class W { void configure(WebSecurity web) { web.ignoring().antMatchers("/a"); } }'
        r = self.routes({'A.java': one, 'S.java': chain % ('', 'authenticated()'), 'W.java': ignored})
        self.assertEqual({k: v['guards'] for k, v in r.items()}, {'GET /a': [], 'GET /api/b': ['authenticated()']})

    def test_rules_written_by_another_function(self):
        """review.behaviour.017: read when the repository holds it, said not to be read otherwise"""
        chain = 'class S { SecurityFilterChain c(HttpSecurity http) { %s } }'
        for body, unsure in (('return Rules.write(http, users);', ['Rules.write(http, users)']),
                             ('http.authorizeHttpRequests(a -> parts.forEach(p -> p.write(a))); return http.build();', ['p.write(a)']),
                             ('http.authorizeHttpRequests(rules); return http.build();', ['http.authorizeHttpRequests(rules)']),
                             ('http.csrf(c -> c.disable()); return http.build();', [])):
            r = self.routes({'OrderController.java': ORDERS, 'S.java': chain % body})['GET /api/orders']
            self.assertEqual((r['guards'], r['unsure']), ([], unsure), body)
        rules = 'class Rules { static SecurityFilterChain write(HttpSecurity h, Users u) { h.authorizeHttpRequests(a -> a.anyRequest().authenticated()); return h.build(); } }'
        r = self.routes({'OrderController.java': ORDERS, 'S.java': chain % 'return Rules.write(http, users);', 'Rules.java': rules})['GET /api/orders']
        self.assertEqual((r['guards'], r['unsure']), (['authenticated()'], []))

    def test_what_stands_before_a_route(self):
        """review.behaviour.017: an interceptor whose name speaks of who calls, where its paths take the route"""
        code = """class Web implements WebMvcConfigurer { public void addInterceptors(InterceptorRegistry registry) {
  registry.addInterceptor(%s).addPathPatterns("/**").excludePathPatterns(%s); } }"""
        for made, but, stands in (('new LoginInterceptor(users)', '"/login"', ['LoginInterceptor']), ('new LoginInterceptor()', '"/api/**"', []),
                                  ('new SaInterceptor(h -> StpUtil.checkLogin())', 'open.all()', ['SaInterceptor']), ('new SaInterceptor()', '"/x"', []),
                                  ('jwtInterceptor', '"/x", "/y"', ['jwtInterceptor']), ('new TimingInterceptor()', '"/x"', [])):
            r = self.routes({'OrderController.java': ORDERS, 'Web.java': code % (made, but)})['GET /api/orders']
            self.assertEqual((r['stands'], r['guards']), (stands, []), (made, but))
        sa = 'class F { SaServletFilter f() { return new SaServletFilter().addInclude("/api/**").setAuth(o -> { %s }); } }'
        for body, stands in (('StpUtil.checkLogin();', ['SaServletFilter']), ('', [])):
            self.assertEqual(self.routes({'OrderController.java': ORDERS, 'F.java': sa % body})['GET /api/orders']['stands'], stands)

    def test_patterns(self):
        """review.behaviour.017"""
        for pattern, path, expected in (('/api/**', '/api', True), ('/api/**', '/api/a/b', True), ('/api/**', '/apis', False), ('/a/*', '/a/{id}', True),
                                        ('/a/*', '/a/b/c', False), ('/a/{x}/c', '/a/{id}/c', True), ('/**', '/', True), ('/*.js', '/a.js', True)):
            self.assertEqual(behaviour_spring.takes(pattern, path), expected, (pattern, path))


class SpringDiffTest(unittest.TestCase):

    def compare(self, before, after):
        with tempfile.TemporaryDirectory() as repo:
            git = lambda *a: subprocess.run(['git', '-C', repo, '-c', 'user.name=t', '-c', 'user.email=t@t.test', *a], check=True, capture_output=True)  # noqa: E731
            git('init', '-q', '-b', 'main')
            for files in (before, after):
                for path, text in files.items():
                    os.makedirs(os.path.dirname(os.path.join(repo, path)), exist_ok=True)
                    with open(os.path.join(repo, path), 'w', encoding='utf-8') as fh:
                        fh.write(text)
                if files is before:
                    git('add', '-A')
                    git('commit', '-q', '-m', 'before')
            return behaviour.compare(repo, 'HEAD')

    files = {'pom.xml': POM % '', 'src/OrderController.java': ORDERS}

    @unittest.skipUnless(languages.ready('java'), 'pip install "diloom[languages]" && diloom languages --get java')
    def test_a_guard_gone_is_to_check(self):
        """review.behaviour.018: a question, never an answer, in a framework read for a short time"""
        gone = ORDERS.replace("  @PreAuthorize(\"hasRole('ADMIN')\")\n", '')
        result = self.compare(self.files, {'src/OrderController.java': gone})
        self.assertEqual(result['applications'], [{'folder': '.', 'framework': 'Spring'}])
        self.assertFalse(result['routes']['opened'])
        row, = result['routes']['unsure']
        self.assertEqual((row['verb'], row['path'], row['line']), ('DELETE', '/api/orders/{id}', 8))
        self.assertIn('short time', row['why'])
        same = self.compare(self.files, {'src/OrderController.java': ORDERS.replace('@PreAuthorize("', '@PreAuthorize( value =\n   "')})
        self.assertEqual(behaviour.total(same), 0)

    @unittest.skipUnless(languages.ready('java'), 'pip install "diloom[languages]" && diloom languages --get java')
    def test_what_may_still_guard_it(self):
        """review.behaviour.018: what stands before it is named, and what a manager of the project decided"""
        web = 'class W { void addInterceptors(InterceptorRegistry r) { r.addInterceptor(new LoginInterceptor()); } }'
        gone = ORDERS.replace("  @PreAuthorize(\"hasRole('ADMIN')\")\n", '')
        row, = self.compare(dict(self.files, **{'src/W.java': web}), {'src/OrderController.java': gone})['routes']['unsure']
        self.assertEqual(row['why'], 'LoginInterceptor still runs before it: does it check who calls?')
        chain = 'class S { SecurityFilterChain c(HttpSecurity http) { http.authorizeHttpRequests(a -> a.requestMatchers("/api/orders").%s); return http.build(); } }'
        for asked, said in (('access(this.manager)', 'decided by this.manager'), ('access("hasRole(\'A\')")', 'short time')):
            result = self.compare(dict(self.files, **{'src/S.java': chain % asked}), {'src/S.java': chain % 'permitAll()'})
            row, = result['routes']['unsure']
            self.assertIn(said, row['why'])

    @unittest.skipUnless(languages.ready('java'), 'pip install "diloom[languages]" && diloom languages --get java')
    def test_an_interface_made_by_a_tool(self):
        """review.behaviour.018: its address is not in the repository, its guard is compared under its name"""
        code = '@RestController class Pets implements PetsApi {\n  %s@Override public Pet addPet(Pet p) { return p; }\n}\n'
        result = self.compare({'pom.xml': POM % '', 'src/Pets.java': code % "@PreAuthorize(\"hasRole('X')\") "}, {'src/Pets.java': code % ''})
        row, = result['routes']['unsure']
        self.assertEqual((row['verb'], row['path']), ('API', 'PetsApi.addPet'))
        settings = '@RestController class Pets extends PetsController {\n  %s@Override public Sort sort() { return s; }\n}\n'
        result = self.compare({'pom.xml': POM % '', 'src/Pets.java': settings % "@Secured(\"X\") "}, {'src/Pets.java': settings % ''})
        self.assertFalse(result['routes']['unsure'])

    def test_without_the_parser(self):
        """review.behaviour.018: the files are named with the command, no silence taken for an answer"""
        with mock.patch.object(languages, 'ready', return_value=False):
            said = behaviour.headline(self.compare(self.files, {'src/OrderController.java': ORDERS + '// more\n'}))
        self.assertIn('src/OrderController.java', said)
        self.assertIn('diloom languages --get java', said)


if __name__ == '__main__':
    unittest.main()
