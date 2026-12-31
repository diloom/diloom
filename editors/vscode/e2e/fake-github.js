// A GitHub in memory for the journeys of the local agent: the issues, comments,
// assignees and pull requests of team/shop, as `diloom agent` reaches them.
const http = require('http');

function start() {
  const issues = {};
  const pulls = [];
  const server = http.createServer((req, res) => {
    let raw = '';
    req.on('data', c => { raw += c; });
    req.on('end', () => {
      const send = (code, body) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(body)); };
      if (!/^Bearer /.test(req.headers.authorization || '')) { return send(401, { message: 'Bad credentials' }); }
      const body = raw ? JSON.parse(raw) : {};
      const p = new URL(req.url, 'http://x').pathname;
      if (p === '/user') { return send(200, { login: 'dev-robin' }); }
      if (p === '/repos/team/shop/issues' && req.method === 'GET') {
        return send(200, Object.entries(issues).filter(([, i]) => i.state === 'open').map(([n, i]) => ({ ...i, number: Number(n) })));
      }
      if (p === '/repos/team/shop/pulls' && req.method === 'POST') {
        pulls.push(body);
        return send(201, { html_url: `http://github.example.com/team/shop/pull/${pulls.length}` });
      }
      if (p === '/graphql') {   // the pull requests closing an issue, open while not merged
        const n = body.variables && body.variables.i;
        const nodes = pulls.map((pr, i) => ({ url: `http://github.example.com/team/shop/pull/${i + 1}`, state: pr.state || 'OPEN', body: pr.body || '' }))
          .filter(pr => pr.body.includes(`Closes #${n}`)).map(({ url, state }) => ({ url, state }));
        return send(200, { data: { repository: { issue: { closedByPullRequestsReferences: { nodes } } } } });
      }
      const m = /^\/repos\/team\/shop\/issues\/(\d+)(\/comments)?$/.exec(p);
      const issue = m && issues[m[1]];
      if (!issue) { return send(404, { message: 'Not Found' }); }
      if (m[2] && req.method === 'POST') { issue.comments.push(body.body); return send(201, {}); }
      if (m[2]) { return send(200, issue.comments.map(c => ({ body: c, user: { type: 'User' } }))); }
      if (req.method === 'PATCH' && body.assignees) { issue.assignees = body.assignees.map(login => ({ login })); }
      return send(200, { ...issue, number: Number(m[1]) });
    });
  });
  server.unref();
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve({
    url: `http://127.0.0.1:${server.address().port}`, issues, pulls,
    add(n, title, requirements) {
      issues[n] = { title, state: 'open', labels: [{ name: 'diloom' }], assignees: [], comments: [],
        html_url: `http://github.example.com/team/shop/issues/${n}`,
        body: `Build requested from Odoo by Ann Owner for the product **Shop**.\n\n` +
          requirements.map(r => `## ${r}\n\nThe system SHALL do it.\n`).join('\n') +
          `\n<!-- diloom\nrequest: ${n}\nproduct: product.shop\nrequirements: [${requirements.join(', ')}]\n-->` };
    },
    stop: () => new Promise(r => server.close(r)),
  })));
}

module.exports = { start };
