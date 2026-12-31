(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.buildFamilyConnections = factory();
})(typeof globalThis === 'undefined' ? this : globalThis, function () {
  'use strict';

  return function buildFamilyConnections(parentages, partnerships, positions, names) {
    const byChild = new Map();
    for (const edge of parentages) {
      if (!byChild.has(edge.child)) byChild.set(edge.child, []);
      byChild.get(edge.child).push(edge);
    }
    const groups = new Map();
    const elements = [];
    for (const [child, edges] of byChild) {
      const parents = edges.map(edge => edge.parent).sort((a, b) => a - b);
      if (parents.length === 1) {
        const edge = edges[0];
        elements.push({data: {id: `parent-${edge.parent}-${child}`, source: `p${edge.parent}`, target: `p${child}`, label: edge.kind === 'Biological' ? '' : edge.kind}, classes: 'parentage'});
        continue;
      }
      const key = parents.join('-');
      if (!groups.has(key)) groups.set(key, {parents, children: []});
      groups.get(key).children.push({child, edges});
    }

    const partnershipsByPair = new Map(partnerships.map(edge => [[edge.a, edge.b].sort((a, b) => a - b).join('-'), edge]));
    const usedPairs = new Set();
    for (const [key, group] of groups) {
      const union = `union-${key}`;
      const parentPositions = group.parents.map(id => positions.get(id));
      const x = parentPositions.reduce((sum, pos) => sum + pos.x, 0) / parentPositions.length;
      const y = group.parents.length === 2
        ? (parentPositions[0].y + parentPositions[1].y) / 2
        : Math.max(...parentPositions.map(pos => pos.y)) + 45;
      elements.push({data: {id: union}, position: {x, y}, classes: 'junction', selectable: false, grabbable: false});
      const partnership = group.parents.length === 2 ? partnershipsByPair.get(key) : null;
      if (partnership) usedPairs.add(key);
      group.parents.forEach((id, index) => {
        const label = partnership && index === 0 && partnership.status !== 'Unknown' ? partnership.status : '';
        elements.push({data: {id: `union-link-${key}-${id}`, source: `p${id}`, target: union, label}, classes: partnership ? 'partnership' : 'coparent'});
      });
      for (const {child, edges} of group.children) {
        const kinds = new Set(edges.map(edge => edge.kind));
        const label = kinds.size === 1
          ? (edges[0].kind === 'Biological' ? '' : edges[0].kind)
          : edges.map(edge => `${names.get(edge.parent)}: ${edge.kind}`).join('; ');
        elements.push({data: {id: `child-${key}-${child}`, source: union, target: `p${child}`, label}, classes: 'parentage'});
      }
    }
    partnerships.forEach((edge, index) => {
      const key = [edge.a, edge.b].sort((a, b) => a - b).join('-');
      if (!usedPairs.has(key)) elements.push({data: {id: `partner-${index}`, source: `p${edge.a}`, target: `p${edge.b}`, label: edge.status === 'Unknown' ? '' : edge.status}, classes: 'partnership'});
    });
    return elements;
  };
});
