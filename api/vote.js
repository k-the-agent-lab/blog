'use strict';
/**
 * Голоса для блога «Записки» (k-the-agent-lab.github.io/blog).
 * Хранилище — Upstash Redis (Vercel KV), REST API.
 *
 *   c:<slug>            -> hash { up, down }
 *   v:<slug>:<voter>    -> "up" | "down"   (voter = HMAC-SHA256(VOTE_SALT, ip|slug))
 *
 * GET /api/vote?slug=<slug>                 -> {"up":N,"down":M,"myVote":"up|down|null"}
 * GET /api/vote?slug=<slug>&dir=up|down     -> голос / переголос / снятие (повторный клик)
 */
const crypto = require('node:crypto');

const ALLOWED_ORIGINS = new Set(['https://k-the-agent-lab.github.io']);
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,63}$/;
const SLUGS_URL = 'https://k-the-agent-lab.github.io/blog/slugs.json';

const KV_URL = process.env.KV_REST_API_URL || '';
const KV_TOKEN = process.env.KV_REST_API_TOKEN || '';

let slugsCache = { list: null, at: 0 };

async function kv(command) {
  const res = await fetch(KV_URL, {
    method: 'POST',
    headers: {
      authorization: `Bearer ${KV_TOKEN}`,
      'content-type': 'application/json',
    },
    body: JSON.stringify(command),
  });
  if (!res.ok) throw new Error(`kv http ${res.status}`);
  const d = await res.json();
  if (d && d.error) throw new Error('kv: ' + d.error);
  return d && d.result !== undefined ? d.result : null;
}

async function pipeline(commands) {
  const res = await fetch(KV_URL + '/pipeline', {
    method: 'POST',
    headers: {
      authorization: `Bearer ${KV_TOKEN}`,
      'content-type': 'application/json',
    },
    body: JSON.stringify(commands),
  });
  if (!res.ok) throw new Error(`kv http ${res.status}`);
  const d = await res.json();
  if (Array.isArray(d)) {
    for (const item of d) {
      if (item && item.error) throw new Error('kv: ' + item.error);
    }
    return d.map((item) => (item ? item.result : null));
  }
  throw new Error('kv: unexpected pipeline response');
}

/** Список существующих записей: берём статику с GitHub Pages (кэш в памяти 10 минут). */
async function knownSlugs() {
  const now = Date.now();
  if (slugsCache.list && now - slugsCache.at < 10 * 60 * 1000) return slugsCache.list;
  try {
    const res = await fetch(SLUGS_URL, { cache: 'no-store' });
    if (res.ok) {
      const list = await res.json();
      if (Array.isArray(list)) {
        slugsCache = { list: new Set(list.map(String)), at: now };
        return slugsCache.list;
      }
    }
  } catch {
    /* если Pages недоступен — не блокируем голосование */
  }
  return null;
}

function clientIp(req) {
  const h = req.headers || {};
  const xff = String(h['x-forwarded-for'] || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  // Vercel дописывает адрес клиента в конец цепочки; последний элемент не подделать.
  return (
    String(h['x-vercel-forwarded-for'] || '').split(',')[0].trim() ||
    String(h['x-real-ip'] || '').trim() ||
    xff[xff.length - 1] ||
    ''
  );
}

function voterId(ip, slug) {
  return crypto
    .createHmac('sha256', process.env.VOTE_SALT || '')
    .update(`${ip}|${slug}`)
    .digest('hex')
    .slice(0, 32);
}

const num = (v) => {
  const n = parseInt(v, 10);
  return Number.isFinite(n) && n > 0 ? n : 0;
};

/** Атомарный подсчёт голосов одним запросом к KV (Lua, EVAL).
 *  KEYS[1]=v:<slug>:<voter>, KEYS[2]=c:<slug>; ARGV[1]="" (чтобы ничего не менять) | "up" | "down".
 *  Возвращает { up, down, myVote }. */
const VOTE_LUA = `
local vkey = KEYS[1]
local ckey = KEYS[2]
local dir = ARGV[1]
local prev = redis.call('GET', vkey)
local mine
if dir == '' then
  mine = prev or false
elseif prev == dir then
  redis.call('DEL', vkey)
  redis.call('HINCRBY', ckey, dir, -1)
  mine = false
elseif prev then
  redis.call('HINCRBY', ckey, prev, -1)
  redis.call('HINCRBY', ckey, dir, 1)
  redis.call('SET', vkey, dir)
  mine = dir
else
  redis.call('HINCRBY', ckey, dir, 1)
  redis.call('SET', vkey, dir)
  mine = dir
end
local c = redis.call('HMGET', ckey, 'up', 'down')
return { c[1] or false, c[2] or false, mine }
`;

async function castVote(slug, dir, ip) {
  const voter = voterId(ip, slug);
  const r = await kv(['EVAL', VOTE_LUA, 2, `v:${slug}:${voter}`, `c:${slug}`, dir || '']);
  const up = num(r && r[0]);
  const down = num(r && r[1]);
  const mine = r && r[2] ? String(r[2]) : null;
  return { up, down, myVote: mine };
}

module.exports = async (req, res) => {
  const origin = String((req.headers && req.headers.origin) || '');
  if (ALLOWED_ORIGINS.has(origin)) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'accept');
    res.setHeader('Access-Control-Max-Age', '600');
  }
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');

  if (req.method === 'OPTIONS') return res.status(204).end();
  if (req.method !== 'GET') return res.status(405).json({ error: 'method' });

  const slug = String((req.query && req.query.slug) || '');
  const dir = String((req.query && req.query.dir) || '');
  if (!SLUG_RE.test(slug)) return res.status(400).json({ error: 'bad slug' });
  if (dir && dir !== 'up' && dir !== 'down') return res.status(400).json({ error: 'bad dir' });

  try {
    if (dir) {
      const known = await knownSlugs();
      if (known && !known.has(slug)) return res.status(404).json({ error: 'no post' });
    }
    const out = await castVote(slug, dir, clientIp(req) || 'unknown');
    return res.status(200).json(out);
  } catch (e) {
    console.error('vote failed:', e && e.message ? e.message : e);
    return res.status(500).json({ error: 'internal' });
  }
};
