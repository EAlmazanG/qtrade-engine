import { acceptsLocalRequest } from '../../local-proxy';
import type { NextRequest } from 'next/server';

const maxUpload = 16 * 1024 * 1024;

function error(status: number, message: string) {
  return Response.json({ detail: { message } }, { status });
}

async function forward(request: NextRequest): Promise<Response> {
  const resource = request.nextUrl.pathname.slice('/api/research/'.length);
  const write = request.method === 'POST';
  const edit = /^datasets\/[a-f0-9]{64}\/(resize|visibility)$/.test(resource);
  if (!acceptsLocalRequest(request))
    return error(403, 'Use the local workspace origin');
  const allowed = write
    ? /^storage\/(runs|patterns|experiments|datasets)\/delete$/.test(
        resource,
      ) ||
      edit ||
      resource === 'fee-profiles/estimate' ||
      resource === 'fee-profiles/entry' ||
      resource === 'patterns/capacity' ||
      resource === 'patterns/preregister' ||
      /^fee-profiles(\/[a-f0-9]{64}\/delete)?$/.test(resource) ||
      /^(patterns|runs|experiments)(\/[a-f0-9]{64}\/(cancel|retry))?$/.test(
        resource,
      ) ||
      /^experiments\/[a-f0-9]{64}\/replay$/.test(resource) ||
      /^datasets(?:\/import-daily)?$/.test(resource)
    : /^storage\/(runs|patterns|experiments|datasets)$/.test(resource) ||
      resource === 'fee-profiles' ||
      /^fee-profiles\/origins\/(runs|patterns|experiments)\/[a-f0-9]{64}$/.test(
        resource,
      ) ||
      resource === 'datasets/capabilities' ||
      resource === 'patterns/catalog' ||
      resource === 'patterns/plans' ||
      /^patterns(\/[a-f0-9]{64}(\/report)?)?$/.test(resource) ||
      /^(strategies|datasets(?:\/[a-f0-9]{64})?|runs(?:\/summaries)?|experiments|runs\/[a-f0-9]{64}(\/(report|summary|candles))?|experiments\/[a-f0-9]{64}(\/report(\/uncertainty)?)?)$/.test(
        resource,
      );
  if (!allowed) return error(404, 'Research endpoint not found');

  const origin = process.env.RESEARCH_API_ORIGIN ?? 'http://127.0.0.1:8000';
  const url = new URL('/api/v1/' + resource + request.nextUrl.search, origin);
  const headers = new Headers();
  const contentType = request.headers.get('content-type');
  if (contentType) headers.set('content-type', contentType);

  const reader = request.body?.getReader();
  const limit =
    resource === 'datasets/import-daily'
      ? 24 * 1024 * 1024
      : resource === 'datasets'
        ? maxUpload
        : 32 * 1024;
  const chunks: Uint8Array[] = [];
  let size = 0;
  if (reader) {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel();
        return error(413, 'The request exceeds the upload limit');
      }
      chunks.push(value);
    }
  }
  const body = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }

  try {
    const upstream = await fetch(url, {
      method: request.method,
      headers,
      body: write ? body : undefined,
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(60_000),
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        'content-type':
          upstream.headers.get('content-type') ?? 'application/json',
        'cache-control': 'no-store',
        'x-content-type-options': 'nosniff',
      },
    });
  } catch {
    return error(502, 'The local research API is unavailable');
  }
}

export { forward as GET, forward as POST };
