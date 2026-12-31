const test = require('node:test');
const assert = require('node:assert/strict');
const build = require('../static/tree/js/family-connections.js');

const positions = new Map([[1, {x: 0, y: 0}], [2, {x: 200, y: 0}], [3, {x: -80, y: 150}], [4, {x: 80, y: 150}], [5, {x: 400, y: 0}], [6, {x: 400, y: 150}]]);
const names = new Map([[1, 'One'], [2, 'Two'], [3, 'Three'], [4, 'Four'], [5, 'Five'], [6, 'Six']]);

test('siblings descend from the same partnership junction', () => {
  const parentages = [
    {parent: 1, child: 3, kind: 'Biological'}, {parent: 2, child: 3, kind: 'Biological'},
    {parent: 1, child: 4, kind: 'Biological'}, {parent: 2, child: 4, kind: 'Biological'},
  ];
  const elements = build(parentages, [{a: 1, b: 2, status: 'Married'}], positions, names);
  const junction = elements.find(element => element.classes === 'junction');
  assert.deepEqual(junction.position, {x: 100, y: 0});
  const partners = elements.filter(element => element.classes === 'partnership');
  assert.equal(partners.length, 2);
  assert.deepEqual(partners.map(edge => edge.data.source).sort(), ['p1', 'p2']);
  assert.ok(partners.every(edge => edge.data.target === junction.data.id));
  const children = elements.filter(element => element.classes === 'parentage');
  assert.deepEqual(children.map(edge => edge.data.target).sort(), ['p3', 'p4']);
  assert.ok(children.every(edge => edge.data.source === junction.data.id));
});

test('single parents remain directly connected to their child', () => {
  const elements = build([{parent: 5, child: 6, kind: 'Adoptive'}], [], positions, names);
  assert.equal(elements.length, 1);
  assert.deepEqual([elements[0].data.source, elements[0].data.target, elements[0].data.label], ['p5', 'p6', 'Adoptive']);
});

test('co-parents need no partnership and mixed parentage stays identifiable', () => {
  const elements = build([{parent: 1, child: 3, kind: 'Adoptive'}, {parent: 2, child: 3, kind: 'Biological'}], [], positions, names);
  assert.equal(elements.filter(element => element.classes === 'coparent').length, 2);
  assert.equal(elements.filter(element => element.classes === 'partnership').length, 0);
  assert.match(elements.find(element => element.classes === 'parentage').data.label, /One: Adoptive/);
  assert.match(elements.find(element => element.classes === 'parentage').data.label, /Two: Biological/);
});

test('different partners and more than two parents have distinct junctions', () => {
  const edges = [
    {parent: 1, child: 3, kind: 'Unknown'}, {parent: 2, child: 3, kind: 'Unknown'},
    {parent: 1, child: 4, kind: 'Unknown'}, {parent: 5, child: 4, kind: 'Unknown'},
    {parent: 1, child: 6, kind: 'Unknown'}, {parent: 2, child: 6, kind: 'Unknown'}, {parent: 5, child: 6, kind: 'Unknown'},
  ];
  const elements = build(edges, [{a: 1, b: 2, status: 'Divorced'}, {a: 1, b: 5, status: 'Married'}], positions, names);
  assert.deepEqual(elements.filter(element => element.classes === 'junction').map(element => element.data.id).sort(), ['union-1-2', 'union-1-2-5', 'union-1-5']);
  assert.equal(elements.find(element => element.data.id === 'child-1-5-4').data.source, 'union-1-5');
});
