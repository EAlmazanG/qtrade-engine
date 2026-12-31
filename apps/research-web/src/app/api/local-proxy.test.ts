/** @jest-environment node */
import type { NextRequest } from 'next/server';
import { POST, GET } from './research/[...path]/route';
import { forwardLocal } from './local-proxy';

function request(
  path: string,
  method: string,
  headers: HeadersInit,
  body?: string,
): NextRequest {
  const url = new URL(path, 'http://127.0.0.1:3000');
  return Object.assign(new Request(url, { method, headers, body }), {
    nextUrl: url,
  }) as NextRequest;
}

const local = { host: '127.0.0.1:3000', origin: 'http://127.0.0.1:3000' };

test('rejects alternate hosts, cross-origin writes and unexpected routes', async () => {
  const path = '/api/local/connections/alpaca';
  expect(
    (
      await forwardLocal(
        request(path, 'PUT', { ...local, origin: 'https://example.test' }),
        'capture',
      )
    ).status,
  ).toBe(403);
  expect(
    (await forwardLocal(request(path, 'PUT', { host: local.host }), 'capture'))
      .status,
  ).toBe(403);
  expect(
    (
      await forwardLocal(
        request('/api/local/connections', 'GET', { host: 'example.test' }),
        'capture',
      )
    ).status,
  ).toBe(403);
  expect(
    (
      await forwardLocal(
        request('/api/ops/v1/unknown', 'GET', local),
        'operations',
      )
    ).status,
  ).toBe(404);
});

test('accepts only bounded JSON and never forwards browser cookies or capture authorization', async () => {
  const path = '/api/local/connections/alpaca';
  const headers = {
    ...local,
    'content-type': 'application/json',
    authorization: 'Bearer fixture',
    cookie: 'a=b',
  };
  const fetch = jest
    .spyOn(global, 'fetch')
    .mockResolvedValue(new Response(null, { status: 204 }));
  try {
    expect(
      (
        await forwardLocal(
          request(path, 'PUT', headers, 'x'.repeat(4097)),
          'capture',
        )
      ).status,
    ).toBe(413);
    expect(
      (
        await forwardLocal(
          request(
            path,
            'PUT',
            { ...local, 'content-type': 'text/plain' },
            '{}',
          ),
          'capture',
        )
      ).status,
    ).toBe(415);
    const accepted = await forwardLocal(
      request(path, 'PUT', headers, '{}'),
      'capture',
    );
    expect(accepted.status).toBe(204);
    expect(accepted.headers.get('cache-control')).toBe('no-store');
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(String(fetch.mock.calls[0][0])).toBe(
      'http://research-capture:8090/connections/alpaca',
    );
    const forwarded = new Headers(fetch.mock.calls[0][1]?.headers);
    expect(forwarded.has('cookie')).toBe(false);
    expect(forwarded.has('authorization')).toBe(false);
  } finally {
    fetch.mockRestore();
  }
});

test('applies the local origin guard to the entire research proxy', async () => {
  const fetch = jest
    .spyOn(global, 'fetch')
    .mockResolvedValue(new Response('{}'));
  try {
    for (const resource of [
      'datasets',
      'runs',
      'experiments',
      'experiments/' + 'a'.repeat(64) + '/cancel',
      'runs/' + 'a'.repeat(64) + '/retry',
      'patterns/' + 'a'.repeat(64) + '/retry',
    ]) {
      const response = await POST(
        request(
          '/api/research/' + resource,
          'POST',
          { ...local, origin: 'https://example.test' },
          '{}',
        ),
      );
      expect(response.status).toBe(403);
    }
    expect(
      (
        await GET(
          request('/api/research/datasets', 'GET', { host: 'example.test' }),
        )
      ).status,
    ).toBe(403);
    expect(fetch).not.toHaveBeenCalled();
    expect(
      (await POST(request('/api/research/runs', 'POST', local, '{}'))).status,
    ).toBe(200);
  } finally {
    fetch.mockRestore();
  }
});
