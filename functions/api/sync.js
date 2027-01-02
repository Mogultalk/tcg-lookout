// POST /api/sync with {items:[...], removed:[...]} in the body -> creates a
// new sync code and stores it. Used by "Create my sync code".
const ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"; // no 0/O/1/I/L, so a code is never ambiguous when read aloud or copied by hand
const TTL = 60 * 60 * 24 * 365; // a code and its data expire after a year of being unused
const MAX_BYTES = 2_000_000; // generous for a card portfolio, small enough to be a deliberate limit rather than an accident

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
}

function randomCode() {
  return Array.from({ length: 10 }, () => ALPHABET[Math.floor(Math.random() * ALPHABET.length)]).join("");
}

function validate(body) {
  if (!body || typeof body !== "object" || !Array.isArray(body.items)) return "Expected {items: [...]}.";
  if (body.removed !== undefined && !Array.isArray(body.removed)) return "\"removed\" must be an array.";
  if (JSON.stringify(body).length > MAX_BYTES) return "That portfolio is too large to sync.";
  return null;
}

export async function onRequestPost({ request, env }) {
  if (!env.PORTFOLIO) return json({ error: "Sync isn't set up on this site yet (missing KV binding)." }, 500);

  let body;
  try { body = await request.json(); } catch { return json({ error: "Invalid JSON body." }, 400); }
  const err = validate(body);
  if (err) return json({ error: err }, 400);

  // Extremely unlikely to collide at this code length, but check a few times anyway.
  let code;
  for (let i = 0; i < 5; i++) {
    code = randomCode();
    if (!(await env.PORTFOLIO.get(code))) break;
  }

  await env.PORTFOLIO.put(code, JSON.stringify({ items: body.items, removed: body.removed || [] }), { expirationTtl: TTL });
  return json({ code });
}
