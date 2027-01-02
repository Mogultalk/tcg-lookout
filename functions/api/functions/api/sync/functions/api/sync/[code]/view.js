// POST /api/sync/:code/view -> creates (or returns the existing) view-only
// code for an edit code. Anyone with the view-only code can GET the
// portfolio but cannot change it.
const ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
const TTL = 60 * 60 * 24 * 365;

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
}

function randomCode() {
  return Array.from({ length: 10 }, () => ALPHABET[Math.floor(Math.random() * ALPHABET.length)]).join("");
}

export async function onRequestPost({ env, params }) {
  if (!env.PORTFOLIO) return json({ error: "Sync isn't set up on this site yet (missing KV binding)." }, 500);
  const code = String(params.code || "").toUpperCase();

  const raw = await env.PORTFOLIO.get(code);
  if (raw === null) return json({ error: "That code doesn't exist." }, 404);
  let data;
  try { data = JSON.parse(raw); } catch { data = null; }
  if (data && data.alias) return json({ error: "That's already a view-only code — it can't have one of its own." }, 400);

  // Idempotent: if this edit code already has a view-only code, hand back the same one.
  const pointerKey = code + ":view";
  const already = await env.PORTFOLIO.get(pointerKey);
  if (already) return json({ viewCode: already });

  let viewCode;
  for (let i = 0; i < 5; i++) {
    viewCode = randomCode();
    if (!(await env.PORTFOLIO.get(viewCode))) break;
  }
  await env.PORTFOLIO.put(viewCode, JSON.stringify({ alias: code }), { expirationTtl: TTL });
  await env.PORTFOLIO.put(pointerKey, viewCode, { expirationTtl: TTL });
  return json({ viewCode });
}
