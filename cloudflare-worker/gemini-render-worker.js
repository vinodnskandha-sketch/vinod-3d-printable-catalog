/**
 * FORGEVERSE 3D — Gemini AI Photo-to-3D Studio Render Worker (Cloudflare Workers)
 *
 * Keeps your GEMINI_API_KEY completely secret on the server (never exposed in GitHub Pages).
 * Deploy in 2 minutes:
 *   1. npx wrangler init forgeverse-render (or paste into Cloudflare Dashboard -> Workers)
 *   2. Set secret: wrangler secret put GEMINI_API_KEY
 *   3. Paste the deployed Worker URL into catalog/config.json -> "gemini_render_endpoint"
 *   4. Rebuild & push: python3 scripts/build_public_site.py && git add . && git commit -m "Enable Gemini AI render" && git push
 */

const ALLOWED_ORIGINS = [
  "https://forgeverse-3d.pages.dev",
  "https://vinodnskandha-sketch.github.io",
  "http://127.0.0.1:8790",
  "http://localhost:8790",
];

// STRICT FREE-TIER GUARDRAILS (Zero Paid Overages)
const MAX_RENDERS_PER_IP_PER_HOUR = 3;
const MAX_GLOBAL_RENDERS_PER_DAY = 40;
const ipHits = new Map();
let dayKey = "";
let dayCount = 0;

function checkFreeTierQuota(ip) {
  const now = Date.now();
  const today = new Date(now).toISOString().slice(0, 10);
  if (dayKey !== today) {
    dayKey = today;
    dayCount = 0;
  }
  if (dayCount >= MAX_GLOBAL_RENDERS_PER_DAY) {
    return { ok: false, reason: "Daily free-tier AI render limit reached. Using instant Studio Preview until tomorrow." };
  }
  const recent = (ipHits.get(ip) || []).filter((t) => now - t < 3600_000);
  if (recent.length >= MAX_RENDERS_PER_IP_PER_HOUR) {
    return { ok: false, reason: "Free-tier limit: max 3 AI renders per hour. Instant Studio Preview remains unlimited!" };
  }
  recent.push(now);
  ipHits.set(ip, recent);
  dayCount += 1;
  return { ok: true, remainingToday: MAX_GLOBAL_RENDERS_PER_DAY - dayCount };
}

function corsHeaders(origin) {
  const allow = ALLOWED_ORIGINS.includes(origin) ? origin : ALLOWED_ORIGINS[0];
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Content-Type": "application/json",
  };
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const headers = corsHeaders(origin);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers });
    }
    if (request.method !== "POST") {
      return new Response(JSON.stringify({ error: "POST required" }), { status: 405, headers });
    }
    if (!ALLOWED_ORIGINS.includes(origin)) {
      return new Response(JSON.stringify({ error: "Forbidden origin" }), { status: 403, headers });
    }
    const contentLen = parseInt(request.headers.get("content-length") || "0", 10);
    if (contentLen > 4 * 1024 * 1024) {
      return new Response(JSON.stringify({ error: "Payload too large (max 4MB)" }), { status: 413, headers });
    }
    if (!env.GEMINI_API_KEY) {
      return new Response(JSON.stringify({ error: "GEMINI_API_KEY secret not configured" }), { status: 500, headers });
    }

    const clientIp = request.headers.get("CF-Connecting-IP") || "unknown";
    const quota = checkFreeTierQuota(clientIp);
    if (!quota.ok) {
      return new Response(JSON.stringify({ error: quota.reason, free_tier_capped: true }), { status: 429, headers });
    }

    try {
      const body = await request.json();
      const photos = Array.isArray(body.photos) ? body.photos.slice(0, 3) : [];
      if (!photos.length) {
        return new Response(JSON.stringify({ error: "Upload at least 1 photo" }), { status: 400, headers });
      }

      const suit = (body.suit || "Natural 3D Figurine (Original Outfit)").toString().slice(0, 120);
      const finish = (body.finish || "Matte Clay").toString().slice(0, 60);
      const scale = (body.scale || "100 mm Desk Scale").toString().slice(0, 60);
      const isNatural = suit.toLowerCase().includes("original") || suit.toLowerCase().includes("natural");

      const outfitInstruction = isNatural
        ? "Keep the person's exact natural hairstyle, facial structure, expression, and original everyday clothing from the reference photos — do NOT add superhero armor or costumes."
        : `Keep the person's exact facial likeness from the reference photos and seamlessly sculpt them wearing an original collectible "${suit}" armor suit.`;

      const prompt = [
        "Create a photorealistic studio product render of a 3D-printable collectible figurine/bust sculpted from the provided reference photo angles (front and side profiles).",
        outfitInstruction,
        `Material finish: ${finish} 3D-printed miniature (${scale}) mounted on a sleek circular chamfered turntable pedestal.`,
        "Lighting: dramatic 3-point studio photography on a clean dark obsidian seamless backdrop, crisp sculptural edges, museum turntable aesthetic, centered square composition, no text or watermarks.",
      ].join(" ");

      const input = [{ type: "text", text: prompt }];
      for (const p of photos) {
        if (p && typeof p.data === "string" && p.data.length > 50) {
          input.push({
            type: "image",
            mime_type: p.mime_type || "image/jpeg",
            data: p.data,
          });
        }
      }

      const apiRes = await fetch("https://generativelanguage.googleapis.com/v1beta/interactions", {
        method: "POST",
        headers: {
          "x-goog-api-key": env.GEMINI_API_KEY,
          "Content-Type": "application/json",
          "Api-Revision": "2026-05-20",
        },
        body: JSON.stringify({
          model: "gemini-nano-banana-2.1",
          input,
        }),
      });

      const data = await apiRes.json();
      if (!apiRes.ok) {
        return new Response(JSON.stringify({ error: data?.error?.message || "Gemini API error" }), {
          status: apiRes.status,
          headers,
        });
      }

      // Extract image from Interactions API response (output_image or outputs array)
      let b64 = data?.output_image?.data || null;
      let mime = data?.output_image?.mime_type || "image/png";
      if (!b64 && Array.isArray(data?.outputs)) {
        for (const out of data.outputs) {
          if (out?.type === "image" && out?.data) {
            b64 = out.data;
            mime = out.mime_type || "image/png";
            break;
          }
        }
      }

      if (!b64) {
        return new Response(JSON.stringify({ error: "No image returned by Gemini model" }), { status: 502, headers });
      }

      return new Response(
        JSON.stringify({
          ok: true,
          engine: "gemini-nano-banana-2.1",
          image_data_url: `data:${mime};base64,${b64}`,
        }),
        { status: 200, headers }
      );
    } catch (err) {
      return new Response(JSON.stringify({ error: String(err) }), { status: 500, headers });
    }
  },
};
