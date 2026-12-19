import type { NextRequest } from 'next/server';

const noStore = {
  'cache-control': 'no-store',
  'x-content-type-options': 'nosniff',
};

function error(status: number, message: string) {
  return Response.json({ error: message }, { status, headers: noStore });
}

export function acceptsLocalRequest(request: NextRequest) {
  const host = request.headers.get('host') ?? '';
  if (!/^(localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?$/.test(host))
    return false;
  const site = request.headers.get('sec-fetch-site');
  if (site && site !== 'same-origin' && site !== 'none') return false;
  const origin = request.headers.get('origin');
  if (origin && origin !== `http://${host}` && origin !== `https://${host}`)
    return false;
  return request.method === 'GET' || origin !== null;
}

export async function forwardLocal(
  request: NextRequest,
  service: 'capture' | 'operations',
) {
  if (!acceptsLocalRequest(request))
    return error(403, 'Use the local workspace origin');
  const prefix = service === 'capture' ? '/api/local/' : '/api/ops/v1/';
  const resource = request.nextUrl.pathname.slice(prefix.length);
  const method = request.method;
  const allowed =
    service === 'capture'
      ? (method === 'GET' &&
          /^(connections|history\/[a-f0-9]{32})$/.test(resource)) ||
        (['PUT', 'DELETE'].includes(method) &&
          /^connections\/(alpaca|massive)$/.test(resource)) ||
        (method === 'POST' && /^(history|research-history)$/.test(resource))
      : (method === 'GET' &&
          /^(state|journal|fills\.csv|commands\/[a-f0-9]{64})$/.test(
            resource,
          )) ||
        (method === 'POST' && resource === 'commands');
  if (!allowed) return error(404, 'Endpoint not found');

  const headers = new Headers();
  const authorization = request.headers.get('authorization');
  if (service === 'operations' && authorization)
    headers.set('authorization', authorization);
  let body: Uint8Array<ArrayBuffer> | undefined;
  if (method === 'POST' || method === 'PUT') {
    if (
      request.headers.get('content-type')?.split(';')[0] !== 'application/json'
    ) {
      return error(415, 'Expected JSON');
    }
    const reader = request.body?.getReader();
    const buffer = new Uint8Array(
      resource === 'research-history' ? 64 * 1024 : 4096,
    );
    let offset = 0;
    if (reader) {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        if (offset + value.byteLength > buffer.byteLength) {
          await reader.cancel();
          return error(413, 'Request exceeds the size limit');
        }
        buffer.set(value, offset);
        offset += value.byteLength;
      }
    }
    body = buffer.subarray(0, offset);
    headers.set('content-type', 'application/json');
  }

  const origin =
    service === 'capture'
      ? (process.env.RESEARCH_CAPTURE_ORIGIN ?? 'http://research-capture:8090')
      : (process.env.PAPER_API_ORIGIN ?? 'http://paper-api:8081');
  const suffix = service === 'operations' ? '/v1/' : '/';
  const query =
    service === 'operations' && resource === 'journal'
      ? request.nextUrl.search
      : '';
  try {
    const upstream = await fetch(new URL(suffix + resource + query, origin), {
      method,
      body,
      headers,
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(
        resource === 'research-history'
          ? 120_000
          : resource === 'history'
            ? 65_000
            : 5000,
      ),
    });
    const output = new Headers(noStore);
    for (const name of ['content-type', 'content-disposition']) {
      const value = upstream.headers.get(name);
      if (value) output.set(name, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      headers: output,
    });
  } catch {
    return error(
      503,
      service === 'capture'
        ? 'Market-data service is offline'
        : 'Paper service is offline',
    );
  }
}
