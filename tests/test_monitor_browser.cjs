const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const script = fs.readFileSync(path.join(__dirname, '../naiyue_rag/monitor/assets/monitor.js'), 'utf8');

function openEvent({ failContinuation = false } = {}) {
  const location = new URL('http://localhost/traces/demo?event=event-60');
  const main = element();
  const requests = [];
  const event = number => ({
    event_id: 'event-' + number, seq: number, kind: 'model_request', state: 'ok', refs: [],
  });

  function element() {
    return {
      children: [], attrs: {},
      setAttribute(key, value) { this.attrs[key] = value; },
      append(...children) { this.children.push(...children); },
      replaceChildren(...children) { this.children = children; },
    };
  }

  const completed = vm.runInNewContext(script, {
    location, URL, URLSearchParams, AbortController,
    history: { replaceState(_state, _title, url) { location.href = url.href; } },
    document: { querySelector: () => main, createElement: element, referrer: '' },
    fetch: async url => {
      requests.push(url);
      if (url.includes('cursor=50')) {
        if (failContinuation) return { ok: false, json: async () => ({ code: 'monitor_storage_unavailable' }) };
        return { ok: true, json: async () => ({ events: Array.from({length: 10}, (_, index) => event(51 + index)), next_cursor: null }) };
      }
      return { ok: true, json: async () => ({
        events: Array.from({length: 50}, (_, index) => event(index + 1)), next_cursor: 50, pinned: [],
      }) };
    },
  });
  return { completed, location, main, requests };
}

function find(node, predicate) {
  if (typeof node !== 'object' || node === null) return undefined;
  if (predicate(node)) return node;
  for (const child of node.children) {
    const match = find(child, predicate);
    if (match) return match;
  }
}

test('a deep link selects an event from the continuation page', async () => {
  const page = openEvent();
  await page.completed;
  assert.deepEqual(page.requests, ['/api/traces/demo', '/api/traces/demo?cursor=50']);
  assert.equal(page.location.searchParams.get('event'), 'event-60');
  const selected = find(page.main, node => node.attrs['aria-pressed'] === 'true');
  assert.match(selected.children[0], /模型调用 · 60/);
});

test('a failed continuation leaves the event link intact and shows the error', async () => {
  const page = openEvent({ failContinuation: true });
  await page.completed;
  assert.equal(page.location.searchParams.get('event'), 'event-60');
  assert.ok(find(page.main, node => node.children.includes('暂时无法读取归档或运行库。')));
});
