/* Relay for Supabase — some ISPs block or throttle supabase.co, while this
   site itself (Vercel) stays reachable. cloudFetch() in src/lib/config.ts
   retries cloud requests through same-origin /api/cloud?p=<path> and this
   route forwards them to the fixed Supabase origin. It injects only the
   publishable key the site already ships in its client bundle, and refuses
   any path outside Supabase's /rest/v1/ and /storage/v1/ APIs. */
import { JL_CLOUD } from '@/lib/config';

export const dynamic = 'force-dynamic';

/* headers worth passing through (the storage upsert flag matters for
   re-uploads; content-type matters for binaries) */
const FORWARDED = ['content-type', 'prefer', 'accept', 'range', 'x-upsert'];

function relayHeaders(req: Request): Headers {
  const h = new Headers();
  h.set('apikey', JL_CLOUD.key);
  h.set('Authorization', 'Bearer ' + JL_CLOUD.key);
  for (const name of FORWARDED) {
    const v = req.headers.get(name);
    if (v) h.set(name, v);
  }
  return h;
}

async function relay(req: Request): Promise<Response> {
  const p = new URL(req.url).searchParams.get('p') || '';
  const ok = (p.indexOf('/rest/v1/') === 0 || p.indexOf('/storage/v1/') === 0) && p.indexOf('//') === -1;
  if (!ok) {
    return new Response(JSON.stringify({ error: 'bad path' }), {
      status: 400,
      headers: { 'content-type': 'application/json' },
    });
  }
  try {
    const init: RequestInit = { method: req.method, headers: relayHeaders(req) };
    if (req.method !== 'GET' && req.method !== 'HEAD') init.body = await req.arrayBuffer();
    const up = await fetch(JL_CLOUD.url + p, init);
    const out = new Headers();
    const ct = up.headers.get('content-type');
    if (ct) out.set('content-type', ct);
    out.set('cache-control', 'no-store');
    return new Response(up.body, { status: up.status, headers: out });
  } catch (e: any) {
    return new Response(JSON.stringify({ error: 'relay failed', detail: String((e && e.message) || e) }), {
      status: 502,
      headers: { 'content-type': 'application/json' },
    });
  }
}

export const GET = relay;
export const POST = relay;
export const PUT = relay;
export const PATCH = relay;
export const DELETE = relay;
