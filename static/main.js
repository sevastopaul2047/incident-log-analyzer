import { $, el, button, jump, cite, pairs, human } from './ui.js';
import { render } from './report.js';

const names = ['database.txt', 'cascade.json', 'memory.txt', 'healthy.txt'];
const scenarios = [
  [
    'Multi-service incident',
    'Follow the database, orders and gateway chain alongside an independent worker failure and recovery signals.',
    [0, 1, 2, 3],
  ],
  [
    'Database cascade',
    'Compare text and JSON records across three services with a shared trace or request ID.',
    [0, 1],
  ],
  [
    'Repeated connection failures',
    'Group two failed database connections and inspect the original targets.',
    [0],
  ],
  ['Worker memory exhaustion', 'Examine a single fatal error without inferring a chain.', [2]],
  [
    'Independent failures',
    'Compare overlapping database and worker failures with no shared identifiers.',
    [0, 2],
  ],
  ['Healthy operation', 'Review a successful health check and database connection.', [3]],
];
let files = [],
  index;
let controller = new AbortController();
const windowInput = $('window');
function valid() {
  return files.length && windowInput.checkValidity();
}
function invalidate() {
  controller.abort();
  controller = new AbortController();
  index = null;
  $('report').hidden = true;
  $('detail').close();
  for (const id of [
    'summary',
    'charts',
    'graph',
    'rows',
    'answer',
    'original',
    'aiStatus',
    'service',
    'severity',
    'active',
  ])
    $(id).replaceChildren();
  for (const id of ['search', 'service', 'severity', 'clear', 'prev', 'next'])
    $(id).oninput = $(id).onclick = null;
  $('generate').disabled = false;
  $('analyze').disabled = !valid();
  $('notice').textContent = !windowInput.checkValidity()
    ? 'Enter a whole number from 1 to 3,600.'
    : files.length
      ? files.length + ' file(s) ready · Analysis stays on this server.'
      : 'Choose a scenario or add files to begin.';
  $('notice').className = windowInput.checkValidity() ? '' : 'error';
}
function warn(text) {
  $('notice').textContent = text;
  $('notice').className = 'error';
}
function setFiles(next, scenario = '') {
  const mib = 1024 * 1024;
  if (next.length > 20 || next.reduce((n, f) => n + f.size, 0) > 20 * mib)
    return warn('Select up to 20 files totaling 20 MiB or less.');
  const bad = next.find((f) => !f.size || f.size > 5 * mib || !/\.(log|txt|json)$/i.test(f.name));
  if (bad)
    return warn(bad.name + ' was rejected. Choose nonempty .txt, .log or .json files up to 5 MiB each.');
  files = next;
  invalidate();
  $('scenario').value = scenario;
  $('selection').replaceChildren(
    ...files.map((f, i) => {
      const li = el('li');
      const remove = button('×', () => setFiles(files.filter((_, j) => j !== i)), 'plain');
      remove.setAttribute('aria-label', 'Remove ' + f.name);
      li.append(el('span', f.name + ' · ' + f.size.toLocaleString() + ' B'), remove);
      return li;
    }),
  );
}
async function sample(id) {
  setFiles([], id);
  if (id === '') return;
  const { signal } = controller;
  $('notice').textContent = 'Loading synthetic logs…';
  try {
    const loaded = await Promise.all(
      scenarios[id][2].map(async (i) => {
        const res = await fetch('/samples/' + names[i], { signal });
        if (!res.ok) throw Error();
        return new File([await res.blob()], names[i]);
      }),
    );
    if (!signal.aborted) setFiles(loaded, id);
  } catch {
    if (!signal.aborted) {
      $('scenario').value = '';
      warn('Could not load samples. Try again or add files.');
    }
  }
}
scenarios.forEach(([title, description], i) => {
  $('scenario').add(new Option(title, i));
  const card = button('', () => {
    sample(String(i));
    location.hash = 'demo';
    jump($('demo'));
  });
  card.append(el('b', title + ' ↗'), el('span', description));
  $('cases').append(card);
});
$('scenario').onchange = (e) => sample(e.target.value);
windowInput.oninput = () => {
  if (!files.length) $('scenario').value = '';
  invalidate();
};
$('drop').onclick = () => $('files').click();
$('files').onchange = (e) => {
  setFiles([...files, ...e.target.files]);
  e.target.value = '';
};
for (const type of ['dragover', 'dragleave', 'drop'])
  $('drop').addEventListener(type, (e) => {
    e.preventDefault();
    $('drop').classList.toggle('over', type === 'dragover');
    if (type === 'drop') setFiles([...files, ...e.dataTransfer.files]);
  });
$('reset').onclick = () => {
  windowInput.value = 30;
  setFiles([]);
};

async function request(path, signal) {
  const body = new FormData();
  files.forEach((f) => body.append('files', f));
  const r = await fetch('/' + path + '?window=' + windowInput.valueAsNumber, {
    method: 'POST',
    body,
    signal,
  });
  if (r.status === 429) throw Error('Rate limit reached. Try again later.');
  const data = await r.json().catch(() => null);
  if (!r.ok || !data)
    throw Error(data?.error || 'Server returned an invalid response. Please try again.');
  return data;
}
$('analyze').onclick = async () => {
  if (!valid()) return;
  invalidate();
  const { signal } = controller;
  $('analyze').disabled = true;
  $('notice').textContent = 'Parsing and correlating events…';
  try {
    const data = await request('investigate', signal);
    if (signal.aborted) return;
    if (!data.events.length) return warn('No events found. Try a nonempty log or JSON array.');
    index = new Map(data.events.map((e) => [e.event_id, e]));
    render(data, index);
    $('notice').textContent = 'Analysis complete · No data sent to AI.';
    $('report').hidden = false;
    jump($('summary'));
  } catch (e) {
    if (!signal.aborted)
      warn(
        e instanceof TypeError
          ? 'Investigation unavailable. Check the server and try again.'
          : e.message,
      );
  } finally {
    if (!signal.aborted) $('analyze').disabled = false;
  }
};

const fields = {
  observed_facts: 'Observed facts',
  possible_causes: 'Possible causes',
  propagation: 'Possible propagation',
  alternatives: 'Alternative explanations',
  uncertainties: 'Uncertainties',
  investigation_steps: 'Investigation steps',
  remediation_steps: 'Suggested remediation',
};
function diagnosis(data) {
  const d = data.diagnosis,
    m = data.evidence,
    u = data.usage;
  const meta = pairs({
    'Requested model': data.requested_model,
    'Returned model': data.actual_model,
    'Selected events': m?.selected_events,
    'Grouped duplicates': m?.grouped_events,
    'Omitted events': m?.omitted_events,
    'Estimated input tokens': m?.estimated_input_tokens,
    'Reported input tokens': u?.prompt_tokens,
    'Reported output tokens': u?.completion_tokens,
    'Reported total tokens': u?.total_tokens,
  });
  $('answer').replaceChildren(meta);
  if (data.status !== 'ok' || !d)
    throw Error(data.message || 'Diagnosis unavailable. You can still inspect the local results.');
  const result = el('div');
  result.append(
    el('h3', 'AI assessment · ' + human(d.conclusion)),
    el('p', d.summary),
    el(
      'p',
      'AI interpretations and recommendations can be wrong even when their citations are valid. Check the original events.',
      'caution',
    ),
  );
  for (const [key, title] of Object.entries(fields)) {
    result.append(el('h4', title));
    if (!d[key].length) result.append(el('p', 'None reported.'));
    for (const item of d[key]) {
      const line = el('p', item.statement ?? item);
      for (const id of item.event_ids || []) line.append(' ', cite(index.get(id)));
      result.append(line);
    }
  }
  $('answer').prepend(result);
}
$('generate').onclick = async () => {
  if (!index) return;
  const { signal } = controller;
  $('generate').disabled = true;
  $('answer').replaceChildren();
  $('aiStatus').textContent = 'Selecting evidence and requesting a diagnosis…';
  try {
    const data = await request('diagnose', signal);
    if (signal.aborted) return;
    diagnosis(data);
    $('aiStatus').textContent = '';
  } catch (e) {
    if (!signal.aborted)
      $('aiStatus').textContent =
        e instanceof TypeError
          ? 'Diagnosis unavailable or invalid response. Local results remain available.'
          : e.message;
  } finally {
    if (!signal.aborted) $('generate').disabled = false;
  }
};
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('commands').textContent);
    $('copy').textContent = 'Copied';
  } catch {
    window.getSelection().selectAllChildren($('commands'));
    $('copy').textContent = 'Text selected';
  }
  setTimeout(() => ($('copy').textContent = 'Copy'), 2200);
};
function menu(open) {
  $('links').classList.toggle('open', open);
  $('menu').setAttribute('aria-expanded', String(open));
}
$('menu').onclick = () => menu(!$('links').classList.contains('open'));
$('links').onclick = () => menu(false);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') menu(false);
});
setFiles([]);
