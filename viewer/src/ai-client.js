// Credentials live only in this module's memory. Never include them in exports.
let code = '';
let token = '';
if (typeof window !== 'undefined') {
  const fragment = new URLSearchParams(window.location.hash.slice(1));
  if (fragment.has('bootstrap')) {
    code = fragment.get('bootstrap') || '';
    fragment.delete('bootstrap');
    const remaining = fragment.toString();
    window.history.replaceState(null, '', window.location.pathname + window.location.search + (remaining ? `#${remaining}` : ''));
  }
}

export function gatewayAvailable() {
  return typeof window !== 'undefined' && window.location.protocol === 'http:' &&
    ['127.0.0.1', 'localhost', '[::1]'].includes(window.location.hostname) && Boolean(code || token);
}

async function request(path, body, signal) {
  if (!gatewayAvailable()) throw new Error('gateway_unavailable');
  const response = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'omit', redirect: 'error', cache: 'no-store', signal,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.error === 'string' ? result.error : 'gateway_error');
  return result;
}

export async function connectGateway() {
  if (!token) {
    const result = await request('/api/session', { code });
    if (typeof result.token !== 'string' || !result.token) throw new Error('gateway_error');
    token = result.token;
    code = '';
  }
  return gatewayStatus();
}

export function gatewayStatus() { return request('/api/status'); }

export function askGateway(body, signal) {
  return request('/api/analyze', body, signal);
}

export function requestBytes(body) {
  return new TextEncoder().encode(JSON.stringify(body)).length;
}

export function estimateRequestCost(body, status) {
  const input = requestBytes(body) + status.input_overhead_tokens;
  return (input * status.pricing.input + status.max_output_tokens * status.pricing.output) / 1e6;
}
