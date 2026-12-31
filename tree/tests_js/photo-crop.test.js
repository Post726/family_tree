const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function setup() {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {value: '', textContent: '', listeners: {}, addEventListener(type, handler) { this.listeners[type] = handler; }});
    return elements.get(id);
  }
  let lastDraw;
  const canvas = element('crop-preview');
  Object.assign(canvas, {width: 256, height: 256, getContext: () => ({clearRect() {}, drawImage(...args) { lastDraw = args; }}), setPointerCapture() {}, getBoundingClientRect: () => ({width: 256, height: 256})});
  Object.assign(element('crop-source'), {naturalWidth: 400, naturalHeight: 200, complete: true});
  element('id_crop_x').value = '0.750';
  element('id_crop_y').value = '0.500';
  element('id_crop_zoom').value = '2.00';
  vm.runInNewContext(fs.readFileSync(require.resolve('../static/tree/js/photo-crop.js'), 'utf8'), {document: {getElementById: element}});
  return {element, lastDraw: () => lastDraw};
}

test('preview matches the server crop coordinates and slider changes', () => {
  const app = setup();
  assert.deepEqual(app.lastDraw().slice(1, 5), [250, 50, 100, 100]);
  app.element('id_crop_x').value = '0';
  app.element('id_crop_x').listeners.input();
  assert.deepEqual(app.lastDraw().slice(1, 5), [0, 50, 100, 100]);
});

test('dragging the preview changes the framing with bounded slider values', () => {
  const app = setup();
  const canvas = app.element('crop-preview');
  canvas.listeners.pointerdown({clientX: 0, clientY: 0, pointerId: 1});
  canvas.listeners.pointermove({clientX: 64, clientY: 0});
  assert.equal(app.element('id_crop_x').value, '0.688');
  canvas.listeners.pointerup();
  canvas.listeners.pointermove({clientX: 128, clientY: 0});
  assert.equal(app.element('id_crop_x').value, '0.688');
});
