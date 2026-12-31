(() => {
  'use strict';
  let data = JSON.parse(document.getElementById('family-tree-data').textContent);
  let people = new Map(data.people.map(person => [person.id, person]));
  let foci = new Set(data.foci);
  let ancestors = data.ancestors;
  let descendants = data.descendants;
  let selectedPerson = null;
  let requestSequence = 0;
  const graph = document.getElementById('family-graph');
  const status = document.getElementById('tree-status');
  const details = document.getElementById('tree-details');
  function makeElements(data) {
    const incoming = new Map(data.people.map(person => [person.id, 0]));
    const children = new Map(data.people.map(person => [person.id, []]));
    const ranks = new Map(data.people.map(person => [person.id, 0]));
    for (const edge of data.parentages) {
      incoming.set(edge.child, incoming.get(edge.child) + 1);
      children.get(edge.parent).push(edge.child);
    }
    // Longest-path generations accommodate multiple parents without duplicating nodes.
    const queue = data.people.filter(person => incoming.get(person.id) === 0).map(person => person.id);
    for (let index = 0; index < queue.length; index++) {
      const id = queue[index];
      for (const child of children.get(id)) {
        ranks.set(child, Math.max(ranks.get(child), ranks.get(id) + 1));
        incoming.set(child, incoming.get(child) - 1);
        if (incoming.get(child) === 0) queue.push(child);
      }
    }
    // Place a partner with no recorded parents at their partner's generation.
    const hasParents = new Set(data.parentages.map(edge => edge.child));
    for (const edge of data.partnerships) {
      if (!hasParents.has(edge.a) && hasParents.has(edge.b)) ranks.set(edge.a, ranks.get(edge.b));
      if (!hasParents.has(edge.b) && hasParents.has(edge.a)) ranks.set(edge.b, ranks.get(edge.a));
    }
    for (const id of queue) {
      for (const child of children.get(id)) ranks.set(child, Math.max(ranks.get(child), ranks.get(id) + 1));
    }
    const generations = new Map();
    for (const person of data.people) {
      const rank = ranks.get(person.id);
      if (!generations.has(rank)) generations.set(rank, []);
      generations.get(rank).push(person);
    }
    const elements = [];
    const coordinates = new Map();
    const positions = new Map();
    const parentIds = new Map(data.people.map(person => [person.id, []]));
    for (const edge of data.parentages) parentIds.get(edge.child).push(edge.parent);
    let previousBottom = null;
    for (const [, row] of [...generations].sort((a, b) => a[0] - b[0])) {
      const meanParentX = person => {
        const xs = parentIds.get(person.id).filter(id => coordinates.has(id)).map(id => coordinates.get(id));
        return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;
      };
      row.sort((a, b) => meanParentX(a) - meanParentX(b) || a.name.localeCompare(b.name));
      // Keep partners together when they share a generation, where possible.
      const remaining = new Map(row.map(person => [person.id, person]));
      const arranged = [];
      for (const person of row) {
        if (!remaining.has(person.id)) continue;
        const pending = [person.id];
        while (pending.length) {
          const id = pending.shift();
          if (!remaining.has(id)) continue;
          arranged.push(remaining.get(id));
          remaining.delete(id);
          for (const edge of data.partnerships) {
            if (edge.a === id && remaining.has(edge.b)) pending.push(edge.b);
            if (edge.b === id && remaining.has(edge.a)) pending.push(edge.a);
          }
        }
      }
      const cardHeight = person => {
        const nameLines = Math.max(1, Math.ceil(Array.from(person.name).length / 10));
        const dateLines = person.birth || person.death ? 1 : 0;
        return Math.max(52, (nameLines + dateLines) * 16 + 18);
      };
      const rowAbove = Math.max(...arranged.map(person => cardHeight(person) / 2 + (person.thumbnail ? 76 : 0)));
      const rowBelow = Math.max(...arranged.map(person => cardHeight(person) / 2));
      const rowY = previousBottom === null ? rowAbove : previousBottom + 90 + rowAbove;
      previousBottom = rowY + rowBelow;
      arranged.forEach((person, index) => {
        const years = person.birth && person.death ? `${person.birth.slice(0, 4)} – ${person.death.slice(0, 4)}` : person.birth ? `b. ${person.birth.slice(0, 4)}` : person.death ? `d. ${person.death.slice(0, 4)}` : '';
        const x = (index - (arranged.length - 1) / 2) * 235;
        const height = cardHeight(person);
        coordinates.set(person.id, x);
        positions.set(person.id, {x, y: rowY});
        const classes = ['person'];
        if (data.foci.includes(person.id)) classes.push('focal');
        for (const [side, offset] of [['left', -90], ['right', 90]]) {
          elements.push({data: {id: `tail-${side}-${person.id}`}, position: {x: x + offset, y: rowY}, classes: `ribbon-tail ${side}`, selectable: false, grabbable: false});
        }
        if (person.thumbnail) {
          elements.push({data: {id: `portrait-${person.id}`, personId: person.id, thumbnail: person.thumbnail}, position: {x, y: rowY - height / 2 - 37}, classes: 'portrait', grabbable: false});
        }
        elements.push({data: {id: `p${person.id}`, label: years ? `${person.name}\n${years}` : person.name, personId: person.id, height}, position: positions.get(person.id), classes: classes.join(' '), grabbable: false});
      });
    }
    elements.push(...buildFamilyConnections(data.parentages, data.partnerships, positions, new Map(data.people.map(person => [person.id, person.name]))));
    return elements;
  }
  const cy = cytoscape({
    container: graph, elements: makeElements(data),
    layout: {name: 'preset', fit: false}, minZoom: .15, maxZoom: 2,
    style: [
      {selector: 'node.person', style: {'shape': 'round-rectangle', 'width': 168, 'height': 'data(height)', 'background-color': '#c5d9bf', 'border-width': 0, 'label': 'data(label)', 'font-family': 'system-ui, sans-serif', 'font-size': 13, 'font-weight': 600, 'color': '#26352a', 'text-wrap': 'wrap', 'text-overflow-wrap': 'anywhere', 'text-max-width': 146, 'text-valign': 'center', 'text-halign': 'center', 'z-index': 3}},
      {selector: 'node.ribbon-tail', style: {'shape': 'polygon', 'width': 26, 'height': 44, 'background-color': '#93ad8d', 'events': 'no', 'z-index': 1}},
      {selector: 'node.ribbon-tail.left', style: {'shape-polygon-points': '-1 -1 1 -1 1 1 -1 1 -0.45 0'}},
      {selector: 'node.ribbon-tail.right', style: {'shape-polygon-points': '-1 -1 1 -1 0.45 0 1 1 -1 1'}},
      {selector: 'node.portrait', style: {'shape': 'ellipse', 'width': 86, 'height': 86, 'background-color': '#e1e9dc', 'background-image': 'data(thumbnail)', 'background-fit': 'cover', 'border-width': 1.5, 'border-color': '#71876f', 'z-index': 2}},
      {selector: 'node.junction', style: {'width': 1, 'height': 1, 'opacity': 0, 'events': 'no'}},
      {selector: 'node.focal', style: {'border-width': 3, 'border-color': '#a6573d', 'background-color': '#d2e1cd'}},
      {selector: 'node.person:selected', style: {'border-width': 3, 'border-color': '#8c432f'}},
      {selector: 'edge.parentage', style: {'width': 2, 'line-color': '#617563', 'curve-style': 'taxi', 'taxi-direction': 'downward', 'target-arrow-shape': 'triangle', 'target-arrow-color': '#617563', 'arrow-scale': .7}},
      {selector: 'edge.partnership', style: {'width': 2, 'line-color': '#a35f49', 'line-style': 'dashed', 'curve-style': 'straight'}},
      {selector: 'edge.coparent', style: {'width': 2, 'line-color': '#617563', 'curve-style': 'straight'}}
    ]
  });
  function selectPerson(id) {
    const person = people.get(Number(id));
    if (!person) return;
    selectedPerson = person.id;
    document.getElementById('detail-name').textContent = person.name;
    document.getElementById('detail-birth').textContent = person.birth || 'Unknown';
    document.getElementById('detail-status').textContent = person.life_status;
    document.getElementById('detail-death').textContent = person.death || 'Unknown';
    document.getElementById('detail-location').textContent = person.birth_location || 'Unknown';
    document.getElementById('detail-link').href = person.url;
    const hasDates = Boolean(person.birth || person.death);
    ['detail-birth-label', 'detail-birth', 'detail-death-label', 'detail-death'].forEach(id => { document.getElementById(id).hidden = !hasDates; });
    document.getElementById('detail-focus').textContent = foci.has(person.id) ? 'Remove as focal person' : 'Add as focal person';
    details.hidden = false;
    cy.nodes().unselect();
    cy.getElementById(`p${person.id}`).select();
  }
  function updateStatus() {
    const scope = foci.size ? `${foci.size} focal ${foci.size === 1 ? 'person' : 'people'}; ${data.omitted} people omitted` : 'Showing everyone';
    status.textContent = `${scope} · Ancestors ${ancestors ? 'on' : 'off'} · Descendants ${descendants ? 'on' : 'off'}`;
  }
  function updateTextAlternative() {
    const select = document.getElementById('tree-keyboard-person');
    const previous = select.value;
    select.replaceChildren();
    for (const person of data.people) {
      const option = document.createElement('option');
      option.value = person.id;
      option.textContent = person.name;
      select.append(option);
    }
    if (people.has(Number(previous))) select.value = previous;
    const description = document.getElementById('tree-text-alternative');
    description.replaceChildren();
    const list = document.createElement('ul');
    const add = text => { const item = document.createElement('li'); item.textContent = text; list.append(item); };
    for (const person of data.people) add(`${person.name}${foci.has(person.id) ? ', focal person' : ''}`);
    for (const edge of data.parentages) add(`${people.get(edge.parent).name} is a ${edge.kind.toLowerCase()} parent of ${people.get(edge.child).name}`);
    for (const edge of data.partnerships) add(`${people.get(edge.a).name} and ${people.get(edge.b).name}: ${edge.status}`);
    description.append(list);
  }
  function centerFoci() {
    let nodes = cy.collection();
    for (const id of foci) nodes = nodes.union(cy.getElementById(`p${id}`));
    if (nodes.length) { cy.zoom(1); cy.center(nodes); }
    else cy.fit(undefined, 35);
  }
  async function refreshTree() {
    const sequence = ++requestSequence;
    const query = new URLSearchParams({filter: '1'});
    if (foci.size) for (const id of foci) query.append('focus', String(id));
    else query.set('scope', 'all');
    if (ancestors) query.set('ancestors', '1');
    if (descendants) query.set('descendants', '1');
    try {
      const response = await fetch(`${graph.dataset.source}?${query}`, {headers: {'Accept': 'application/json'}, credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) throw new Error('Unable to load the tree');
      const next = await response.json();
      if (sequence !== requestSequence) return;
      const zoom = cy.zoom();
      const pan = cy.pan();
      data = next;
      people = new Map(data.people.map(person => [person.id, person]));
      foci = new Set(data.foci);
      ancestors = data.ancestors;
      descendants = data.descendants;
      cy.elements().remove();
      cy.add(makeElements(data));
      cy.layout({name: 'preset', fit: false}).run();
      cy.zoom(zoom);
      cy.pan(pan);
      if (selectedPerson !== null && people.has(selectedPerson) && !details.hidden) selectPerson(selectedPerson);
      else details.hidden = true;
      updateStatus();
      updateTextAlternative();
    } catch (error) {
      if (sequence !== requestSequence) return;
      foci = new Set(data.foci);
      ancestors = data.ancestors;
      descendants = data.descendants;
      status.textContent = 'Unable to update the tree. Please try again.';
    }
  }
  function toggleFocus(id) {
    id = Number(id);
    if (!people.has(id)) return;
    if (foci.has(id)) foci.delete(id); else foci.add(id);
    refreshTree();
  }
  cy.on('tap', 'node.person, node.portrait', event => {
    const original = event.originalEvent;
    if (original && (original.ctrlKey || original.metaKey)) toggleFocus(event.target.data('personId'));
    else selectPerson(event.target.data('personId'));
  });
  document.querySelector('.tree-details-close').addEventListener('click', () => { details.hidden = true; cy.nodes().unselect(); graph.focus(); });
  document.getElementById('detail-focus').addEventListener('click', () => toggleFocus(selectedPerson));
  document.getElementById('tree-keyboard-details').addEventListener('click', () => selectPerson(document.getElementById('tree-keyboard-person').value));
  graph.addEventListener('pointerdown', () => graph.focus({preventScroll: true}));
  graph.addEventListener('keydown', event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const offsets = {ArrowUp: {x: 0, y: 80}, ArrowDown: {x: 0, y: -80}, ArrowLeft: {x: 80, y: 0}, ArrowRight: {x: -80, y: 0}};
    if (offsets[event.key]) cy.panBy(offsets[event.key]);
    else if (['+', '=', '-', '_'].includes(event.key)) cy.zoom({level: cy.zoom() * (event.key === '+' || event.key === '=' ? 1.25 : .8), renderedPosition: {x: cy.width() / 2, y: cy.height() / 2}});
    else if (event.key === '0') cy.fit(undefined, 35);
    else if (event.key.toLowerCase() === 'c') centerFoci();
    else if (event.key.toLowerCase() === 'a') { ancestors = !ancestors; refreshTree(); }
    else if (event.key.toLowerCase() === 'd') { descendants = !descendants; refreshTree(); }
    else if (event.key === 'Escape') { details.hidden = true; cy.nodes().unselect(); }
    else return;
    event.preventDefault();
  });
  updateStatus();
  updateTextAlternative();
  if (foci.size) centerFoci(); else cy.fit(undefined, 35);
})();
