import { $, el, button, short, cite, human } from './ui.js';

function svg(tag, attrs) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}

export function graph(data, index, focus) {
  const root = $('graph'),
    links = data.relationships;
  const connected = new Set(links.flatMap((l) => l.services));
  const isolated = [...new Set(data.events.map((e) => e.service).filter((s) => s && !connected.has(s)))];
  root.replaceChildren(
    el('h3', 'Service relationships'),
    el(
      'p',
      links.length
        ? 'Select a line to inspect possible links. Connections do not establish causation.'
        : 'No cross-service relationships detected.',
    ),
  );
  if (links.length) {
    const legend = el('div', null, 'legend');
    legend.append(el('span', 'Shared identifier'), el('span', 'Heuristic'));
    const layout = el('div', null, 'grid');
    const map = svg('svg', {
      viewBox: '0 0 480 310',
      role: 'group',
      'aria-label': 'Connected services',
    });
    const side = el('div'),
      picker = el('select'),
      detail = el('div');
    picker.setAttribute('aria-label', 'Inspect relationship');
    links.forEach((l, i) =>
      picker.add(
        new Option(
          i + 1 + '. ' + l.services.map((s) => short(s, 40)).join(' ↔ ') + ' · ' + l.strength,
          i,
        ),
      ),
    );
    side.append(picker, detail);
    layout.append(map, side);
    root.append(legend, layout);
    // Bound the diagram to eight services. Every link remains accessible via the selector.
    function show(i) {
      picker.value = i;
      const selected = links[i];
      const names = [...new Set([...selected.services, ...connected])].slice(0, 8);
      const coords = new Map(
        names.map((s, j) => {
          const angle = (2 * Math.PI * j) / names.length + Math.PI;
          return [s, [240 + 159 * Math.cos(angle), 155 + 124 * Math.sin(angle)]];
        }),
      );
      const pairs = new Map();
      for (const [j, l] of links.entries()) {
        const [a, b] = l.services.slice().sort();
        if (!coords.has(a) || !coords.has(b)) continue;
        const key = JSON.stringify([a, b, l.strength]);
        if (!pairs.has(key)) pairs.set(key, { a, b, items: [] });
        pairs.get(key).items.push(j);
      }
      map.replaceChildren();
      for (const { a, b, items } of pairs.values()) {
        const [x, y] = coords.get(a),
          [u, v] = coords.get(b);
        const weak = links[items[0]].strength === 'heuristic';
        const active = items.includes(i);
        const path =
          'M' +
          x +
          ' ' +
          y +
          ' Q' +
          ((x + u) / 2 + (weak ? (y - v) * 0.16 : 0)) +
          ' ' +
          ((y + v) / 2 + (weak ? (u - x) * 0.16 : 0)) +
          ' ' +
          u +
          ' ' +
          v;
        const group = svg('g', {
          tabindex: 0,
          role: 'button',
          'aria-label':
            a + ' and ' + b + ', ' + items.length + ' ' + links[items[0]].strength + ' links',
          'aria-pressed': active,
        });
        group.append(
          svg('path', { d: path, stroke: 'transparent', 'stroke-width': 22, fill: 'none' }),
          svg('path', {
            d: path,
            stroke: weak ? '#a36b24' : '#327572',
            'stroke-width': active ? 5 : 2,
            'stroke-dasharray': weak ? '7 5' : 'none',
            fill: 'none',
          }),
        );
        group.onclick = () => show(items[(items.indexOf(i) + 1) % items.length]);
        group.onkeydown = (e) => {
          if (['Enter', ' '].includes(e.key)) {
            e.preventDefault();
            group.onclick();
            picker.focus();
          }
        };
        map.append(group);
      }
      for (const [s, [x, y]] of coords) {
        const g = svg('g', { transform: 'translate(' + x + ' ' + y + ')' });
        const label = svg('text', { 'text-anchor': 'middle', y: 5 });
        label.textContent = short(s, 12);
        const title = svg('title', {});
        title.textContent = s;
        g.append(
          svg('rect', {
            x: -62,
            y: -20,
            width: 124,
            height: 40,
            rx: 9,
            fill: '#eff8f6',
            stroke: '#77a4a0',
          }),
          label,
          title,
        );
        map.append(g);
      }
      detail.replaceChildren(
        el('p', selected.explanation),
        el(
          'small',
          selected.seconds == null ? 'Time difference unknown' : selected.seconds + ' s apart',
        ),
        el('p', selected.signals.map(human).join(' · ')),
      );
      for (const id of selected.event_ids) {
        const e = index.get(id),
          line = el('p');
        line.append(
          cite(e),
          ' ' + e.service + ' · ' + short(e.message),
          el('br'),
          el('small', 'Trace ' + (e.trace_id || '—') + ' · Request ' + (e.request_id || '—')),
        );
        detail.append(line);
      }
      detail.append(
        button('View pair in explorer', () =>
          focus({ ids: selected.event_ids, title: 'Relationship ' + (i + 1) }),
        ),
      );
    }
    if (connected.size > 8)
      root.append(
        el(
          'small',
          'Showing up to eight linked services. Use the selector to inspect all returned links.',
        ),
      );
    picker.onchange = () => show(Number(picker.value));
    show(0);
  }
  if (isolated.length) {
    const nodes = el('div', null, 'isolated');
    nodes.append(el('small', 'No detected link'));
    for (const name of isolated.slice(0, 20))
      nodes.append(button(short(name, 40), () => focus({ name })));
    if (isolated.length > 20)
      nodes.append(el('small', 'First 20 shown · All services available in explorer'));
    root.append(nodes);
  }
}
