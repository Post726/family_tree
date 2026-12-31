const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const buildFamilyConnections = require('../static/tree/js/family-connections.js');

function setup(overrides = {}) {
  const data = {
    foci: [], ancestors: true, descendants: true, show_all: true, omitted: 0,
    people: [
      {id: 1, name: 'No dates', birth: '', death: '', life_status: 'Unknown', birth_location: '', url: '/people/1/'},
      {id: 2, name: 'One date', birth: '1988-07-26', death: '', life_status: 'Unknown', birth_location: '', thumbnail: '/photos/example/thumbnail/', url: '/people/2/'},
    ], parentages: [], partnerships: [],
  };
  if (overrides.firstPerson) Object.assign(data.people[0], overrides.firstPerson);
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      id, hidden: false, textContent: '', value: '', dataset: {}, children: [], listeners: {},
      addEventListener(type, handler) { this.listeners[type] = handler; },
      replaceChildren() { this.children = []; },
      append(child) { this.children.push(child); if (!this.value && child.value) this.value = String(child.value); },
      focus() {},
    });
    return elements.get(id);
  }
  element('family-tree-data').textContent = JSON.stringify(data);
  element('family-graph').dataset.source = '/tree/data/';
  const document = {getElementById: element, querySelector: () => element('close'), createElement: () => element(Symbol())};
  let onTap, tapSelector, rendered, options;
  const cy = {
    on(type, selector, handler) { tapSelector = selector; onTap = handler; }, nodes: () => ({unselect() {}}),
    getElementById: id => ({id, length: 1, select() {}}),
    collection: () => ({length: 0, union(node) { return {length: 1, union: this.union}; }}),
    zoom(value) { if (value === undefined) return 1; }, pan(value) { if (value === undefined) return {x: 0, y: 0}; },
    width: () => 800, height: () => 600, center() {}, fit() {}, panBy() {},
    elements: () => ({remove() {}}), add(value) { rendered = value; }, layout: () => ({run() {}}),
  };
  function cytoscape(value) { options = value; rendered = value.elements; return cy; }
  const requests = [];
  async function fetch(url) {
    const query = new URL(url, 'http://local').searchParams;
    requests.push(query);
    return {ok: true, json: async () => ({...data, foci: query.getAll('focus').map(Number), show_all: query.get('scope') === 'all', ancestors: query.has('ancestors'), descendants: query.has('descendants')})};
  }
  const code = fs.readFileSync(require.resolve('../static/tree/js/family-tree.js'), 'utf8');
  vm.runInNewContext(code, {document, cytoscape, buildFamilyConnections, URLSearchParams, fetch});
  return {element, tap: (id, ctrlKey = false) => onTap({target: {data: () => id}, originalEvent: {ctrlKey}}), requests, options, tapSelector, rendered: () => rendered};
}

test('date labels and detail fields are omitted when both dates are unknown', () => {
  const app = setup();
  assert.equal(app.rendered().find(element => element.data.id === 'p1').data.label, 'No dates');
  assert.equal(app.rendered().find(element => element.data.id === 'p2').data.label, 'One date\nb. 1988');
  assert.equal(app.rendered().find(element => element.data.id === 'portrait-1'), undefined);
  const portrait = app.rendered().find(element => element.data.id === 'portrait-2');
  const ribbon = app.rendered().find(element => element.data.id === 'p2');
  assert.equal(portrait.data.thumbnail, '/photos/example/thumbnail/');
  assert.equal(portrait.position.x, ribbon.position.x);
  assert.ok(portrait.position.y < ribbon.position.y);
  assert.ok(ribbon.data.height >= 52);
  assert.equal(app.rendered().filter(element => element.data.id.startsWith('tail-') && element.data.id.endsWith('-1')).length, 2);
  assert.equal(app.options.style.find(item => item.selector === 'node.portrait').style['background-fit'], 'cover');
  assert.equal(app.options.style.find(item => item.selector === 'node.person').style['text-valign'], 'center');
  assert.match(app.tapSelector, /node\.portrait/);
  assert.equal(app.options.style.find(item => item.selector === 'edge.parentage').style.label, undefined);
  assert.equal(app.options.style.find(item => item.selector === 'edge.partnership').style.label, undefined);
  app.tap(1);
  assert.equal(app.element('detail-birth').hidden, true);
  assert.equal(app.element('detail-death').hidden, true);
  app.tap(2);
  assert.equal(app.element('detail-birth').hidden, false);
  assert.equal(app.element('detail-birth').textContent, '1988-07-26');
});

test('long names expand the ribbon instead of being cut off', () => {
  const name = 'A very long family name that needs additional room to wrap';
  const app = setup({firstPerson: {name}});
  const ribbon = app.rendered().find(element => element.data.id === 'p1');
  assert.equal(ribbon.data.label, name);
  assert.ok(ribbon.data.height > 52);
  assert.equal(app.options.style.find(item => item.selector === 'node.person').style['text-overflow-wrap'], 'anywhere');
});

test('control-click toggles multiple focal people and clearing them requests everyone', async () => {
  const app = setup();
  const wait = () => new Promise(resolve => setImmediate(resolve));
  app.tap(1, true); await wait();
  assert.deepEqual(app.requests.at(-1).getAll('focus'), ['1']);
  app.tap(2, true); await wait();
  assert.deepEqual(app.requests.at(-1).getAll('focus'), ['1', '2']);
  app.tap(1, true); await wait();
  assert.deepEqual(app.requests.at(-1).getAll('focus'), ['2']);
  app.tap(2, true); await wait();
  assert.equal(app.requests.at(-1).get('scope'), 'all');
});

test('keyboard filters and the details focal action work without a mouse modifier', async () => {
  const app = setup();
  const wait = () => new Promise(resolve => setImmediate(resolve));
  app.tap(1);
  app.element('detail-focus').listeners.click();
  await wait();
  assert.deepEqual(app.requests.at(-1).getAll('focus'), ['1']);
  let prevented = false;
  app.element('family-graph').listeners.keydown({key: 'a', ctrlKey: false, metaKey: false, altKey: false, preventDefault() { prevented = true; }});
  await wait();
  assert.equal(prevented, true);
  assert.equal(app.requests.at(-1).has('ancestors'), false);
  assert.equal(app.requests.at(-1).get('descendants'), '1');
});
