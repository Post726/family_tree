(() => {
  'use strict';
  const canvas = document.getElementById('crop-preview');
  const context = canvas.getContext('2d');
  const image = document.getElementById('crop-source');
  const x = document.getElementById('id_crop_x');
  const y = document.getElementById('id_crop_y');
  const zoom = document.getElementById('id_crop_zoom');
  const status = document.getElementById('crop-preview-status');
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  status.textContent = 'Loading photo preview…';

  function draw() {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const width = image.naturalWidth;
    const height = image.naturalHeight;
    const side = Math.min(width, height) / Number(zoom.value);
    const left = clamp(Number(x.value) * width - side / 2, 0, width - side);
    const top = clamp(Number(y.value) * height - side / 2, 0, height - side);
    status.textContent = '';
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, left, top, side, side, 0, 0, canvas.width, canvas.height);
  }
  for (const input of [x, y, zoom]) input.addEventListener('input', draw);
  image.addEventListener('load', draw);
  image.addEventListener('error', () => { status.textContent = 'Could not load the photo preview.'; });
  if (image.complete) {
    if (image.naturalWidth) draw();
    else status.textContent = 'Could not load the photo preview.';
  }

  let last = null;
  canvas.addEventListener('pointerdown', event => {
    if (!image.naturalWidth) return;
    last = {x: event.clientX, y: event.clientY};
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (!last) return;
    const bounds = canvas.getBoundingClientRect();
    const side = Math.min(image.naturalWidth, image.naturalHeight) / Number(zoom.value);
    x.value = clamp(Number(x.value) - (event.clientX - last.x) / bounds.width * side / image.naturalWidth, 0, 1).toFixed(3);
    y.value = clamp(Number(y.value) - (event.clientY - last.y) / bounds.height * side / image.naturalHeight, 0, 1).toFixed(3);
    last = {x: event.clientX, y: event.clientY};
    draw();
  });
  const stop = () => { last = null; };
  canvas.addEventListener('pointerup', stop);
  canvas.addEventListener('pointercancel', stop);
})();
