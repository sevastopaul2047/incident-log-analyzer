import { $, el, button, jump, inspect, cite, short, service, human, isError } from './ui.js';
import { graph } from './relationships.js';

function overview({ statistics: s, timeline, relationships }) {
  const known = timeline.filter((e) => e.timestamp_status === 'normalized');
  const named = new Set(timeline.map((e) => e.service).filter(Boolean));
  const affected = new Set(
    timeline
      .filter(isError)
      .map((e) => e.service)
      .filter(Boolean),
  );
  const counts = new Map();
  for (const e of timeline) for (const l of e.limitations) counts.set(l, (counts.get(l) || 0) + 1);
  const recognized = timeline.length - (counts.get('unrecognized_format') || 0);
  const box = $('summary');
  const warnings = s.by_severity.WARN || 0;
  box.replaceChildren(
    el(
      'h3',
      s.error_count
        ? 'Failure signals'
        : warnings
          ? 'Warnings detected'
          : s.by_severity.UNKNOWN
            ? 'No explicit errors · Partial coverage'
            : 'No errors or warnings recorded',
    ),
  );
  const stats = el('div', null, 'stats');
  for (const [label, n] of Object.entries({
    'Total events': s.total_events,
    'Errors incl. fatal': s.error_count,
    Warnings: warnings,
    'Named services': named.size || '—',
    'With errors': affected.size || (s.error_count ? '—' : 0),
    'Possible links': relationships.length,
  })) {
    const item = el('div');
    item.append(el('strong', n), el('small', label));
    stats.append(item);
  }
  box.append(
    stats,
    el(
      'p',
      known.length
        ? 'UTC · ' + known[0].timestamp + ' — ' + known.at(-1).timestamp
        : 'No comparable timestamps',
    ),
    el(
      'p',
      recognized +
        ' / ' +
        s.total_events +
        ' recognized · ' +
        known.length +
        ' ordered · ' +
        (counts.size
          ? [...counts].map(([k, n]) => human(k) + ' (' + n + ')').join(', ')
          : 'No parsing limitations reported'),
    ),
  );
}

function explorer(events) {
  const search = $('search'),
    svc = $('service'),
    level = $('severity');
  let page = 0,
    scope = null,
    label = '',
    matches = [];
  const size = 20;
  search.value = '';
  const categories = [];
  for (const [select, field, all] of [
    [svc, service, 'All services'],
    [level, (e) => e.severity, 'All severities'],
  ]) {
    const values = [...new Set(events.map(field))].sort();
    categories.push({ select, values, all });
    select.replaceChildren();
  }
  // Bound the DOM even if each record has a different service label.
  function options(q) {
    for (const { select, values, all } of categories) {
      if (select.options.length && values.length <= 200) continue;
      const current = select.value;
      const subset =
        values.length <= 200 ? values : values.filter((v) => v.toLowerCase().includes(q)).slice(0, 200);
      if (current && !subset.includes(current)) subset.unshift(current);
      select.replaceChildren(new Option(all, ''));
      for (const val of subset) select.add(new Option(short(val, 80), val));
      select.value = current;
    }
  }
  function draw() {
    const pages = Math.max(1, Math.ceil(matches.length / size));
    $('page').textContent = page + 1 + ' / ' + pages;
    $('prev').disabled = !page;
    $('next').disabled = page + 1 >= pages;
    $('rows').replaceChildren();
    for (const e of matches.slice(page * size, (page + 1) * size)) {
      const row = el('tr'),
        time = el(
          'td',
          e.timestamp_status === 'normalized'
            ? e.timestamp.replace('T', ' ')
            : human(e.timestamp_status) + ' ' + (e.timestamp ?? ''),
        );
      time.append(el('br'), cite(e));
      const severity = el('td');
      severity.append(el('b', short(e.severity, 25), tone(e.severity)));
      row.append(
        time,
        severity,
        el('td', short(service(e), 70)),
        el('td', short(e.message, 180)),
        el('td', short(e.source_filename, 60) + ' · ' + e.line_number),
      );
      row.onclick = (ev) => {
        if (!ev.target.closest('button')) inspect(e);
      };
      $('rows').append(row);
    }
  }
  function filter() {
    const q = search.value.trim().toLowerCase();
    options(q);
    matches = events.filter(
      (e) =>
        (!scope || scope.has(e.event_id)) &&
        (!svc.value || svc.value === service(e)) &&
        (!level.value || level.value === e.severity) &&
        (!q ||
          [
            e.original_text,
            e.source_filename,
            e.event_id,
            e.message,
            e.service,
            e.request_id,
            e.trace_id,
          ].some((v) => v?.toLowerCase().includes(q))),
    );
    page = 0;
    const hint = categories.some((c) => c.values.length > 200)
      ? 'First 200 options shown. Search to narrow the lists.'
      : '';
    $('active').textContent = [
      matches.length + ' of ' + events.length + ' events',
      label,
      svc.value,
      level.value,
      q && '“' + q + '”',
      hint,
    ]
      .filter(Boolean)
      .join(' · ');
    draw();
  }
  function focus({ ids, title = '', severity = '', name = '' } = {}) {
    search.value = '';
    for (const [select, value] of [
      [svc, name],
      [level, severity],
    ]) {
      if (value && !Array.from(select.options).some((o) => o.value === value))
        select.add(new Option(short(value, 80), value));
      select.value = value;
    }
    scope = ids ? new Set(ids) : null;
    label = title;
    filter();
    jump($('events'));
  }
  $('prev').onclick = () => {
    page--;
    draw();
    jump($('events'));
  };
  $('next').onclick = () => {
    page++;
    draw();
    jump($('events'));
  };
  $('clear').onclick = () => focus();
  search.oninput = svc.oninput = level.oninput = filter;
  filter();
  return focus;
}
function tone(level) {
  return { ERROR: 'bad', FATAL: 'bad', WARN: 'amber', INFO: 'blue' }[level] || 'other';
}
function panel(title) {
  const node = el('article', null, 'panel');
  node.append(el('h3', title));
  $('charts').append(node);
  return node;
}
function bars(title, values, focus, bySeverity = false) {
  const node = panel(title);
  const entries = Object.entries(values).sort((a, b) => b[1] - a[1]);
  if (!entries.length) node.append(el('p', 'No errors recorded.'));
  if (entries.length > 10) node.append(el('small', 'Top 10 · See explorer for all categories'));
  for (const [name, n] of entries.slice(0, 10)) {
    const bar = button('', () => focus(bySeverity ? { severity: name } : { name }), 'bar');
    const track = el('span'),
      fill = el('i', null, bySeverity ? tone(name) : 'bad');
    fill.style.width = (n / entries[0][1]) * 100 + '%';
    track.append(fill);
    bar.append(el('span', short(name, 32)), track, el('b', n));
    node.append(bar);
  }
}
function activity(events, focus) {
  const node = panel('Error activity · UTC');
  const errors = events.filter(isError),
    timed = errors.filter((e) => e.timestamp_status === 'normalized');
  if (!timed.length)
    return node.append(
      el('p', errors.length ? 'No errors with known UTC times.' : 'No errors recorded.'),
    );
  const start = Date.parse(timed[0].timestamp),
    end = Date.parse(timed.at(-1).timestamp);
  const width = Math.max(1, Math.ceil((end - start + 1) / 12));
  const bins = Array.from({ length: Math.floor((end - start) / width) + 1 }, () => []);
  for (const e of timed) bins[Math.floor((Date.parse(e.timestamp) - start) / width)].push(e.event_id);
  const plot = el('div', null, 'plot');
  const max = Math.max(...bins.map((b) => b.length));
  bins.forEach((ids, i) => {
    const title =
      new Date(start + i * width).toISOString() +
      ' – ' +
      new Date(Math.min(end, start + (i + 1) * width - 1)).toISOString();
    const b = button('', () => focus({ ids, title }));
    b.title = title;
    b.setAttribute('aria-label', ids.length + ' errors · ' + title);
    b.disabled = !ids.length;
    const fill = el('i');
    fill.style.height = (ids.length / max) * 76 + 'px';
    b.append(el('span', ids.length), fill);
    plot.append(b);
  });
  const labels = el('div', null, 'row');
  labels.append(el('small', timed[0].timestamp), el('small', timed.at(-1).timestamp));
  node.append(
    plot,
    labels,
    el('small', errors.length - timed.length + ' excluded for unknown times · ' + width + ' ms bins'),
  );
}
function patterns(groups, index, focus) {
  const node = panel('Repeated error patterns');
  if (!groups.length) return node.append(el('p', 'No repeated errors.'));
  node.append(el('small', 'Ranked by frequency. Repetition alone cannot establish cause.'));
  let offset = 0;
  const more = button('More patterns', () => {
    offset += 5;
    draw();
  });
  const back = button('Previous', () => {
    offset -= 5;
    draw();
  });
  const list = el('div');
  node.append(list, back, more);
  function draw() {
    list.replaceChildren();
    for (const g of groups.slice(offset, offset + 5)) {
      const b = button(
        '',
        () => focus({ ids: g.event_ids, title: 'Pattern · ' + short(g.pattern) }),
        'pattern',
      );
      const services = new Set(g.event_ids.map((id) => service(index.get(id))));
      const fill = el('i');
      fill.style.width = (g.count / groups[0].count) * 100 + '%';
      b.append(
        el('b', g.count + ' × ' + short(g.pattern, 160)),
        el('small', short([...services].join(', ')) + ' · ' + g.event_ids.slice(0, 3).join(', ')),
        fill,
      );
      list.append(b);
    }
    back.hidden = !offset;
    more.hidden = offset + 5 >= groups.length;
  }
  draw();
}
export function render(data, index) {
  overview(data);
  const focus = explorer(data.timeline);
  $('charts').replaceChildren();
  activity(data.timeline, focus);
  bars('Severity distribution', data.statistics.by_severity, focus, true);
  bars('Errors by service', data.statistics.errors_by_service, ({ name }) =>
    focus({
      name,
      title: 'Errors',
      ids: data.events.filter((e) => service(e) === name && isError(e)).map((e) => e.event_id),
    }),
  );
  patterns(data.repeated_errors, index, focus);
  graph(data, index, focus);
}
