/* Cloud sync & file storage — SAME Supabase project as the original site
   (js/config.js), so this app shares the same cloud data and files. */
export const JL_CLOUD = {
  url: 'https://xntlkyjjxhtmojaamxvc.supabase.co',
  key: 'sb_publishable_lShSA_dy3AYAGRx0Qy_p8Q_nKJTLyBw', // publishable key — safe for browsers
  user: 'main',        // single-user profile key
  bucket: 'jl-files',  // storage bucket
};

export function cloudEnabled(): boolean {
  return Boolean(JL_CLOUD.url && JL_CLOUD.key);
}

export function cloudHeaders(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { apikey: JL_CLOUD.key, Authorization: 'Bearer ' + JL_CLOUD.key };
  if (extra) for (const k of Object.keys(extra)) h[k] = extra[k];
  return h;
}

/* storage PATH for one stored file — feed it to cloudFetch() */
export function cloudFilePath(id: string): string {
  return (
    '/storage/v1/object/' + JL_CLOUD.bucket + '/' +
    encodeURIComponent(JL_CLOUD.user || 'main') + '/' + encodeURIComponent(id)
  );
}

/* fetch a cloud path (e.g. '/rest/v1/user_data?...') from the browser.
   Some ISPs block or throttle supabase.co — the socket either refuses or
   hangs forever — while this site itself (Vercel) stays reachable. So the
   request first tries Supabase directly; if it fails OR stalls for 4s, the
   SAME request is retried through this site's own /api/cloud relay, which
   forwards it to Supabase from Vercel's network. */
export function cloudFetch(path: string, init?: RequestInit): Promise<Response> {
  const viaRelay = () => fetch('/api/cloud?p=' + encodeURIComponent(path), init);
  const direct = fetch(JL_CLOUD.url + path, init);
  direct.catch(() => {}); /* the relay may answer instead — never an unhandled rejection */
  const settled = direct.then(
    (res): { won: boolean; res?: Response } => ({ won: true, res }),
    (): { won: boolean; res?: Response } => ({ won: false })
  );
  const stalled = new Promise<{ won: boolean; res?: Response }>((resolve) => {
    setTimeout(() => resolve({ won: false }), 4000);
  });
  return Promise.race([settled, stalled]).then((out) => (out.res ? out.res : viaRelay()));
}
