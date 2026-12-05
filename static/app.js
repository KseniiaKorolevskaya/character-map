const $ = (id) => document.getElementById(id);
let result;
let graphState = { shownNodes: [], shownEdges: [], positions: new Map(), nodeMap: new Map(), neighbors: new Map() };

const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined && text !== null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};

$('source').oninput = () => $('length').textContent = `${[...$('source').value].length} / 30 000`;

$('example').onclick = () => {
  $('source').value = 'Родион Раскольников встретил Дмитрия Разумихина. Раскольников рассказал Разумихину о Соне Мармеладовой. Софья Мармеладова внимательно слушала Родиона Раскольникова. Позже Разумихин снова заговорил с Раскольниковым, а Соня посмотрела на него.';
  $('source').oninput();
};

$('run').onclick = async () => {
  if (!$('source').value.trim()) {
    $('status').textContent = 'Введите текст.';
    return;
  }

  $('run').disabled = true;
  $('status').textContent = 'Анализируем текст…';
  $('results').hidden = true;

  try {
    const r = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: $('source').value })
    });

    if (!r.ok) throw Error(`Ошибка API: ${r.status}`);
    result = await r.json();
    render();
    $('status').textContent = result.warnings.join('\n') || 'Анализ завершён.';
  } catch (e) {
    $('status').textContent = e.message;
  } finally {
    $('run').disabled = false;
  }
};

function render() {
  $('results').hidden = false;
  $('stats').replaceChildren();

  const statsData = [
    ['Персонажи', result.characters.length],
    ['Упоминания', result.characters.reduce((s, c) => s + c.count, 0)],
    ['Связи', result.graph.edges.length]
  ];

  for (const [name, value] of statsData) {
    const d = el('div', '', 'stat');
    d.append(el('b', value), el('span', name));
    $('stats').append(d);
  }

  $('filter').value = '';
  people();
  draw();
  $('json').textContent = JSON.stringify(result, null, 2);
  $('api').href = '/api/analyses/' + result.analysis_id;
}

function people() {
  const root = $('characters');
  root.replaceChildren();
  const max = result.characters[0]?.count || 1;
  const query = $('filter').value.toLowerCase().trim();

  const filtered = result.characters.filter(c => c.canonical_name.toLowerCase().includes(query));

  for (const c of filtered) {
    const d = el('details', '', 'person');
    const summary = el('summary', `${c.canonical_name} · ${c.count}`);
    d.append(summary);

    const bar = el('div', '', 'bar');
    bar.style.width = `${100 * c.count / max}%`;
    d.append(bar);

    for (const m of c.mentions) {
      d.append(el('p', `${m.text} [${m.start}, ${m.end})`));
    }

    summary.addEventListener('mouseenter', () => highlightNode(c.canonical_name));
    summary.addEventListener('mouseleave', clearHighlight);
    root.append(d);
  }
}

$('filter').oninput = () => { if (result) people(); };

function draw() {
  const svg = $('graph');
  svg.replaceChildren();

  const nodes = [...result.graph.nodes].sort((a, b) => b.count - a.count).slice(0, 30);
  const nodeIds = new Set(nodes.map(n => n.id));
  const edges = result.graph.edges.filter(e => nodeIds.has(e.source) && nodeIds.has(e.target));

  const positions = new Map();
  const nodeMap = new Map(nodes.map(n => [n.id, n]));
  const neighbors = new Map(nodes.map(n => [n.id, new Set()]));

  const addSvg = (tag, attrs, text, parent = svg) => {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (text !== undefined && text !== null) e.textContent = text;
    parent.append(e);
    return e;
  };

  if (!nodes.length) {
    addSvg('text', { x: 350, y: 270, 'text-anchor': 'middle', fill: '#55615a' }, 'Нет персонажей');
    $('edges').replaceChildren();
    $('graphInfo').textContent = 'После анализа здесь появится интерактивная карта связей.';
    return;
  }

  const centerX = 350;
  const centerY = 270;
  const mainNode = nodes[0];
  positions.set(mainNode.id, [centerX, centerY]);

  const orbit = nodes.slice(1);
  orbit.forEach((n, i) => {
    const angle = (2 * Math.PI * i / Math.max(orbit.length, 1)) - Math.PI / 2;
    const ring = orbit.length <= 6 ? 170 : orbit.length <= 12 ? 190 : 210;
    positions.set(n.id, [centerX + ring * Math.cos(angle), centerY + (ring - 15) * Math.sin(angle)]);
  });

  graphState = { shownNodes: nodes, shownEdges: edges, positions, nodeMap, neighbors };

  const edgeLayer = addSvg('g', { class: 'edge-layer' });
  const labelLayer = addSvg('g', { class: 'label-layer' });
  const nodeLayer = addSvg('g', { class: 'node-layer' });

  const maxNodeCount = Math.max(...nodes.map(n => n.count), 1);
  const maxWeight = Math.max(...edges.map(e => e.weight), 1);

  edges.forEach(edge => {
    neighbors.get(edge.source)?.add(edge.target);
    neighbors.get(edge.target)?.add(edge.source);

    const [x1, y1] = positions.get(edge.source);
    const [x2, y2] = positions.get(edge.target);

    const line = addSvg('line', {
      x1, y1, x2, y2,
      stroke: '#8ba08a',
      'stroke-width': 1.5 + (edge.weight / maxWeight) * 5,
      opacity: .8,
      'data-source': edge.source,
      'data-target': edge.target,
      'data-weight': edge.weight,
      class: 'graph-edge'
    }, null, edgeLayer);

    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
    title.textContent = `${edge.source} — ${edge.target}: ${edge.weight}`;
    line.append(title);

    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2;

    const labelGroup = addSvg('g', {
      class: 'edge-label-group',
      'data-source': edge.source,
      'data-target': edge.target
    }, null, labelLayer);

    addSvg('rect', {
      x: mx - 12,
      y: my - 11,
      width: 24,
      height: 20,
      rx: 8,
      class: 'edge-label-bg'
    }, null, labelGroup);

    addSvg('text', {
      x: mx,
      y: my + 4,
      'text-anchor': 'middle',
      class: 'edge-label'
    }, String(edge.weight), labelGroup);
  });

  nodes.forEach(node => {
    const [x, y] = positions.get(node.id);
    const r = 12 + (node.count / maxNodeCount) * 18;

    const group = addSvg('g', {
      class: 'node-group',
      'data-node': node.id,
      tabindex: 0,
      role: 'button'
    }, null, nodeLayer);

    const circle = addSvg('circle', {
      cx: x,
      cy: y,
      r,
      fill: node.id === mainNode.id ? '#39533d' : '#55735a',
      stroke: '#f7f5ef',
      'stroke-width': 3,
      class: 'graph-node'
    }, null, group);

    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
    title.textContent = `${node.id}: ${node.count}`;
    circle.append(title);

    addSvg('text', {
      x,
      y: y + r + 18,
      'text-anchor': 'middle',
      class: 'node-text'
    }, node.id, group);

    group.addEventListener('mouseenter', () => highlightNode(node.id));
    group.addEventListener('mouseleave', clearHighlight);
    group.addEventListener('focus', () => highlightNode(node.id));
    group.addEventListener('blur', clearHighlight);
  });

  $('edges').replaceChildren();
  if (result.graph.nodes.length > 30) {
    $('edges').append(el('p', 'На схеме показаны 30 самых частотных персонажей. В JSON доступны все узлы.'));
  }

  for (const edge of edges) {
    const item = el('span', `${edge.source} — ${edge.target}: ${edge.weight}`, 'edge-item');
    item.addEventListener('mouseenter', () => highlightPair(edge.source, edge.target));
    item.addEventListener('mouseleave', clearHighlight);
    $('edges').append(item);
  }

  $('graphInfo').innerHTML = '<strong>Интерактивная карта</strong>Наведите курсор на узел графа, чтобы увидеть число упоминаний и связанные с ним персонажи.';
}

function highlightNode(nodeId) {
  if (!graphState.nodeMap.has(nodeId)) return;

  const neighbors = graphState.neighbors.get(nodeId) || new Set();
  const related = new Set([nodeId, ...neighbors]);
  const svg = $('graph');

  svg.querySelectorAll('.node-group').forEach(group => {
    const id = group.dataset.node;
    group.style.opacity = related.has(id) ? '1' : '.24';
  });

  svg.querySelectorAll('.graph-edge, .edge-label-group').forEach(item => {
    const s = item.dataset.source;
    const t = item.dataset.target;
    const active = s === nodeId || t === nodeId;
    item.style.opacity = active ? '1' : '.12';
  });

  const node = graphState.nodeMap.get(nodeId);
  const linkedEdges = graphState.shownEdges.filter(e => e.source === nodeId || e.target === nodeId);
  const linkedText = linkedEdges.length
    ? linkedEdges.map(e => `${e.source === nodeId ? e.target : e.source} (${e.weight})`).join(', ')
    : 'нет явных связей';

  $('graphInfo').innerHTML = `<strong>${node.id}</strong>Упоминаний: ${node.count}<br>Связанные персонажи: ${linkedText}`;
}

function highlightPair(a, b) {
  const svg = $('graph');

  svg.querySelectorAll('.node-group').forEach(group => {
    const id = group.dataset.node;
    group.style.opacity = (id === a || id === b) ? '1' : '.22';
  });

  svg.querySelectorAll('.graph-edge, .edge-label-group').forEach(item => {
    const s = item.dataset.source;
    const t = item.dataset.target;
    const active = (s === a && t === b) || (s === b && t === a);
    item.style.opacity = active ? '1' : '.12';
  });

  const edge = graphState.shownEdges.find(e =>
    (e.source === a && e.target === b) || (e.source === b && e.target === a)
  );

  if (edge) {
    $('graphInfo').innerHTML = `<strong>${edge.source} — ${edge.target}</strong>Общие предложения: ${edge.weight}`;
  }
}

function clearHighlight() {
  const svg = $('graph');
  svg.querySelectorAll('.node-group').forEach(group => group.style.opacity = '1');
  svg.querySelectorAll('.graph-edge, .edge-label-group').forEach(item => item.style.opacity = '.85');
  $('graphInfo').innerHTML = '<strong>Интерактивная карта</strong>Наведите курсор на узел графа, чтобы увидеть число упоминаний и связанные с ним персонажи.';
}

$('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'analysis.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};