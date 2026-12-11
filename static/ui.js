export const $ = (id) => document.getElementById(id);
export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
export function button(label, action, cls) {
  const b = el('button', label, cls);
  b.onclick = action;
  return b;
}
export function jump(node) {
  node.tabIndex = -1;
  node.focus({ preventScroll: true });
  node.scrollIntoView({ block: 'start' });
}
export const short = (text, n = 100) => (text.length > n ? text.slice(0, n) + '…' : text);
export const human = (text) => text.replaceAll('_', ' ');
export const service = (e) => e.service || 'UNKNOWN';
export const isError = (e) => ['ERROR', 'FATAL'].includes(e.severity);
export function pairs(entries) {
  const dl = el('dl');
  for (const [key, value] of Object.entries(entries))
    dl.append(el('dt', key), el('dd', value ?? 'Unavailable'));
  return dl;
}
export function inspect(e) {
  $('original').replaceChildren(
    el('pre', e.original_text),
    pairs({
      'Event ID': e.event_id,
      Source: e.source_filename,
      Line: e.line_number,
      Service: e.service,
      Severity: e.severity,
      Timestamp: e.timestamp,
      'Original time': e.timestamp_original,
      Status: human(e.timestamp_status),
      'Request ID': e.request_id,
      'Trace ID': e.trace_id,
      Limitations: e.limitations.map(human).join(', ') || 'None reported',
    }),
  );
  $('detail').showModal();
  $('detail').scrollTop = 0;
}
export const cite = (e) => button(e.event_id, () => inspect(e), 'cite');
