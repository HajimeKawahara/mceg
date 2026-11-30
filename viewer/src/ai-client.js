// Credentials live only in this module's memory. Never include them in exports.
let code = '';
let token = '';
let connecting;
let latestStatus;
const statusListeners = new Set();
const errorCodes = new Set([
  'gateway_unavailable', 'gateway_error', 'invalid_request', 'request_too_large',
  'invalid_origin', 'invalid_host', 'unauthorized', 'invalid_bootstrap', 'api_key_missing',
  'busy', 'duplicate_request', 'budget_exceeded', 'provider_timeout', 'provider_error',
  'incomplete_response', 'provider_authentication', 'provider_permission', 'provider_quota',
  'provider_rate_limit', 'provider_context_length', 'provider_model', 'provider_rejected',
  'provider_connection', 'provider_unavailable', 'provider_invalid_response',
  'provider_input_limit', 'provider_input_mismatch',
  'translation_incomplete', 'translation_changed_protected_content', 'translation_unsafe',
]);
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
  if (!response.ok) {
    const error = new Error(errorCodes.has(result.error) ? result.error : 'gateway_error');
    if (Number.isInteger(result.provider_status) && result.provider_status >= 100 && result.provider_status <= 599) {
      error.providerStatus = result.provider_status;
    }
    throw error;
  }
  if (result.budget && latestStatus) publishStatus({ ...latestStatus, usage: result.budget });
  return result;
}

export async function connectGateway() {
  if (!token) {
    // Multiple translation controls share one single-use bootstrap exchange.
    connecting ??= (async () => {
      const result = await request('/api/session', { code });
      if (typeof result.token !== 'string' || !result.token) throw new Error('gateway_error');
      token = result.token;
      code = '';
    })().finally(() => { connecting = null; });
    await connecting;
  }
  return gatewayStatus();
}

function publishStatus(value) {
  latestStatus = value;
  for (const listener of statusListeners) listener(value);
  return value;
}

export function subscribeGatewayStatus(listener) {
  statusListeners.add(listener);
  if (latestStatus) listener(latestStatus);
  return () => statusListeners.delete(listener);
}

export async function gatewayStatus() { return publishStatus(await request('/api/status')); }

export function askGateway(body, signal) {
  return request('/api/analyze', body, signal);
}

export function translateGateway(body, signal) { return request('/api/translate', body, signal); }

export function gatewayErrorInfo(error) {
  return { code: errorCodes.has(error?.message) ? error.message : 'gateway_error',
    providerStatus: Number.isInteger(error?.providerStatus) && error.providerStatus >= 100 && error.providerStatus <= 599
      ? error.providerStatus : null };
}

export function requestBytes(body) {
  return new TextEncoder().encode(JSON.stringify(body)).length;
}

export function estimateRequestCost(body, status) {
  const overhead = Object.hasOwn(body, 'text') ? status.translation_input_overhead_tokens ?? status.input_overhead_tokens : status.input_overhead_tokens;
  const input = requestBytes(body) + overhead;
  return (input * status.pricing.input + status.max_output_tokens * status.pricing.output) / 1e6;
}
