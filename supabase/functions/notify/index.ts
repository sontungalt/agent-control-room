// Edge Function "notify": Database Webhook on approvals INSERT -> Web Push to every subscribed phone.
//
// Secrets (set with `supabase secrets set`): VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT.
// SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are injected by Supabase automatically.

import webpush from "npm:web-push@3.6.7";

const PAGE_HOST = "sontungalt.github.io";

type Row = { id: number; agent: string; action: string; detail: string | null; status: string; logged_only?: boolean };
type Sub = { id: number; endpoint: string; p256dh: string; auth: string };

export function shouldNotify(record: Partial<Row> | undefined | null): boolean {
  return !!record && record.status === "pending" && !record.logged_only;
}

export function buildPayload(record: Row): string {
  return JSON.stringify({
    id: record.id,
    title: `${record.agent} wants ${record.action}`,
    body: record.detail || "",
  });
}

async function rest(path: string, init: RequestInit = {}): Promise<Response> {
  const url = Deno.env.get("SUPABASE_URL")!;
  const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
  const headers = new Headers(init.headers);
  headers.set("apikey", key);
  headers.set("Authorization", `Bearer ${key}`);
  return await fetch(`${url}/rest/v1/${path}`, { ...init, headers });
}

async function handle(req: Request): Promise<Response> {
  if (req.method !== "POST") return new Response("method not allowed", { status: 405 });
  const payload = await req.json().catch(() => null);
  const record: Row | undefined = payload?.record;
  if (!shouldNotify(record)) return Response.json({ skipped: true });

  const pub = Deno.env.get("VAPID_PUBLIC_KEY");
  const priv = Deno.env.get("VAPID_PRIVATE_KEY");
  const subject = Deno.env.get("VAPID_SUBJECT") || `https://${PAGE_HOST}/agent-control-room/`;
  if (!pub || !priv) return Response.json({ error: "missing VAPID keys" }, { status: 500 });
  webpush.setVapidDetails(subject, pub, priv);

  const res = await rest("push_subscriptions?select=id,endpoint,p256dh,auth");
  if (!res.ok) return Response.json({ error: `subscriptions: ${res.status}` }, { status: 500 });
  const subs: Sub[] = await res.json();

  const body = buildPayload(record!);
  let sent = 0;
  const gone: number[] = [];
  await Promise.all(subs.map(async (s) => {
    try {
      await webpush.sendNotification({ endpoint: s.endpoint, keys: { p256dh: s.p256dh, auth: s.auth } }, body);
      sent++;
    } catch (err) {
      const code = (err as { statusCode?: number }).statusCode;
      if (code === 404 || code === 410) gone.push(s.id);
      else console.error("push failed", code ?? String(err));
    }
  }));

  if (gone.length) await rest(`push_subscriptions?id=in.(${gone.join(",")})`, { method: "DELETE" });
  return Response.json({ sent, removed: gone.length });
}

if (import.meta.main) Deno.serve(handle);
