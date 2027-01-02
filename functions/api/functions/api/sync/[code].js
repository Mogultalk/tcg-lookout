// GET  /api/sync/:code -> returns {items:[...], removed:[...], readOnly} stored
//      under that code. If the code is a view-only code, this transparently
//      reads the linked edit code's data instead, marked readOnly: true.
// POST /api/sync/:code -> overwrites it with {items:[...], removed:[...]} from
//      the body. Rejected with 403 if the code is view-only.
const TTL = 60 * 60 * 24 * 365;
const MAX_BYTES = 2_000_000;

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
}

function validate(body) {
  if (!body || typeof body !== "object" || !Array.isArray(body.items)) return "Expected {items: [...]}.";
  if (body.removed !== undefined && !Array.isArray(body.removed)) return "\"removed\" must be an array.";
  if (JSON.stringify(body).length > MAX_BYTES) return "That portfolio is too large to sync.";
  return null;
}

export async function onRequestGet({ env, params }) {
  if (!env.PORTFOLIO) return json({ error: "Sync isn't set up on this site yet (missing KV binding)." }, 500);
  const code = String(params.code || "").toUpperCase();
  const raw = await env.PORTFOLIO.get(code);
  if (raw === null) return json({ error: "No portfolio found for that code." }, 404);

  let data;
  try { data = JSON.parse(raw); } catch { return json({ error: "That code's data looks corrupted." }, 500); }

  if (data.alias) {
    const targetRaw = await env.PORTFOLIO.get(data.alias);
    if (targetRaw === null) return json({ error: "No portfolio found for that code." }, 404);
    const target = JSON.parse(targetRaw);
    return json({ items: target.items, removed: target.removed, readOnly: true });
  }
  return json({ items: data.items, removed: data.removed, readOnly: false });
}

export async function onRequestPost({ request, env, params }) {
  if (!env.PORTFOLIO) return json({ error: "Sync isn't set up on this site yet (missing KV binding)." }, 500);
  const code = String(params.code || "").toUpperCase();
  const existingRaw = await env.PORTFOLIO.get(code);
  if (existingRaw === null) return json({ error: "That code doesn't exist. Get a new one first." }, 404);

  let existing;
  try { existing = JSON.parse(existingRaw); } catch { existing = null; }
  if (existing && existing.alias) return json({ error: "This is a view-only code and can't be used to make changes." }, 403);

  let body;
  try { body = await request.json(); } catch { return json({ error: "Invalid JSON body." }, 400); }
  const err = validate(body);
  if (err) return json({ error: err }, 400);

  await env.PORTFOLIO.put(code, JSON.stringify({ items: body.items, removed: body.removed || [] }), { expirationTtl: TTL });
  return json({ ok: true });
}
