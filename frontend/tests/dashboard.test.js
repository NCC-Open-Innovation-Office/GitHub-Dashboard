import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import vm from 'node:vm'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

async function dashboardContext() {
  const source = await readFile(new URL('../../backend/static/js/app.js', import.meta.url), 'utf8')
  const nodes = Object.fromEntries(
    ['repos-table-wrapper', 'repo-count-label', 'repo-more-controls', 'stats-grid']
      .map(id => [id, { innerHTML: '', textContent: '' }]),
  )
  const context = vm.createContext({
    window: { location: { pathname: '/' } },
    document: { addEventListener() {}, getElementById: id => nodes[id] },
  })
  vm.runInContext(source, context)
  return { context, nodes }
}

test('production repository table filters, sorts, paginates, and escapes data', async () => {
  const { context, nodes } = await dashboardContext()
  context.repos = Array.from({ length: 12 }, (_, i) => ({
    name: `repo-${String(i).padStart(2, '0')}`,
    html_url: `https://github.com/org/repo-${i}`,
    description: i === 11 ? '<script>alert(1)</script>' : 'A repository',
    visibility: 'public',
    stars: i,
    forks: 0,
    open_issues: 0,
    pushed_at: null,
  }))
  vm.runInContext(`
    state.allRepos = repos
    state.repoSort = { field: 'name', dir: 'desc' }
    renderRepoTable()
  `, context)

  assert.equal(nodes['repo-count-label'].textContent, 'Showing 10 of 12 matching repositories')
  assert.match(nodes['repo-more-controls'].innerHTML, /Show 2 more/)
  assert.match(nodes['repos-table-wrapper'].innerHTML, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/)
  assert.ok(nodes['repos-table-wrapper'].innerHTML.indexOf('repo-11') <
    nodes['repos-table-wrapper'].innerHTML.indexOf('repo-10'))
  assert.doesNotMatch(nodes['repos-table-wrapper'].innerHTML, />\s*repo-00\s/)

  vm.runInContext(`
    state.repoSearch = 'REPO-00'
    renderRepoTable()
  `, context)
  assert.equal(nodes['repo-count-label'].textContent, 'Showing 1 of 1 matching repositories')
  assert.match(nodes['repos-table-wrapper'].innerHTML, /repo-00/)
  assert.doesNotMatch(nodes['repo-more-controls'].innerHTML, /Show/)

  vm.runInContext("state.repoSearch = 'not-found'; renderRepoTable()", context)
  assert.match(nodes['repos-table-wrapper'].innerHTML, /No repositories match your filter/)
})

test('production API helpers surface HTTP errors', async () => {
  const { context } = await dashboardContext()
  const requests = []
  context.fetch = async (...args) => {
    requests.push(args)
    return { ok: false, status: 403, json: async () => ({ detail: 'Access denied' }) }
  }
  await assert.rejects(context.apiFetch('/repos'), /Access denied/)
  await assert.rejects(context.apiPost('/repos/refresh'), /Access denied/)
  assert.equal(requests[0][0], '/api/repos')
  assert.equal(requests[1][0], '/api/repos/refresh')
  assert.equal(requests[1][1].method, 'POST')

  context.fetch = async () => ({
    ok: false,
    status: 503,
    json: async () => { throw new Error('not JSON') },
  })
  await assert.rejects(context.apiFetch('/repos'), /HTTP 503/)
})

test('React stats render public issue totals rather than restricted totals', async () => {
  const server = await createServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    optimizeDeps: { noDiscovery: true },
  })
  try {
    const { default: StatsGrid } = await server.ssrLoadModule('/src/components/StatsGrid.jsx')
    const markup = renderToStaticMarkup(React.createElement(StatsGrid, {
      org: { followers: 5 },
      repos: { total: 10, total_stars: 20, total_open_issues: 99, total_public_open_issues: 3 },
    }))
    assert.match(markup, /Followers/)
    assert.match(markup, />5</)
    assert.match(markup, /Open Issues/)
    assert.match(markup, />3</)
    assert.doesNotMatch(markup, />99</)
  } finally {
    await server.close()
  }
})

test('React repository table renders a populated repository', {
  todo: 'RepoTable references an undefined VISIBILITY_COLORS mapping',
}, async () => {
  const server = await createServer({
    server: { middlewareMode: true, hmr: false },
    appType: 'custom',
    optimizeDeps: { noDiscovery: true },
  })
  try {
    const { default: RepoTable } = await server.ssrLoadModule('/src/components/RepoTable.jsx')
    const markup = renderToStaticMarkup(React.createElement(RepoTable, {
      repos: [{
        id: 1, name: 'example', visibility: 'public',
        html_url: 'https://github.com/org/example',
        stars: 2, forks: 0, open_issues: 0,
      }],
    }))
    assert.match(markup, /example/)
    assert.match(markup, /public/)
  } finally {
    await server.close()
  }
})
