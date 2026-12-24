
import { createHash, timingSafeEqual } from 'node:crypto';
import { ROLES } from '../../../lib/data';

export const runtime = 'nodejs';
export const maxDuration = 120;

const hash = v => createHash('sha256').update(v || '').digest();

export async function POST(req) {
  const b = await req.json().catch(() => ({}));
  const topic = String(b.topic || '').trim().slice(0, 500);
  const zh = b.lang === 'zh';
  const who = ROLES.filter(r => Array.isArray(b.ids) && b.ids.includes(r.id));

  const { AI_API_KEY, AI_MODEL, APP_ACCESS_CODE } = process.env;

  if (!APP_ACCESS_CODE || !timingSafeEqual(hash(req.headers.get('x-access-code')), hash(APP_ACCESS_CODE))) {
    return Response.json({ error: 'Wrong or missing access code' }, { status: 401 });
  }

  if (!topic || !who.length) {
    return Response.json({ error: 'Topic and attendees required' }, { status: 400 });
  }

  const key = (AI_API_KEY || '').trim();
  const model = (AI_MODEL || '').trim();

  if (!model || !/^sk-ant-[a-zA-Z0-9_-]+$/.test(key)) {
    return Response.json({ error: 'Invalid AI configuration' }, { status: 503 });
  }

  const redact = v => String(v || 'No details')
    .split(key).join('[REDACTED]')
    .split(APP_ACCESS_CODE).join('[REDACTED]')
    .replace(/sk-ant-[a-zA-Z0-9_-]+/g, '[REDACTED]')
    .slice(0, 500);

  const system = `You are the AUTOVEST AI CAPITAL investment committee.
Language: ${zh ? 'Chinese' : 'English'}.
Participants: ${who.map(r => zh ? r.zh : r.en).join(', ')}.
Each participant must provide an independent opinion.
Discuss opportunities, risks and risk management.
Finish with a committee conclusion.
You have no live market data. Do not invent prices, news or financial figures.
Paper trading only. Not financial advice.`;

  try {
    const res = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      signal: AbortSignal.timeout(100000),
      headers: {
        'content-type': 'application/json',
        'x-api-key': key,
        'anthropic-version': '2023-06-01'
      },
      body: JSON.stringify({
        model,
        max_tokens: 1500,
        system,
        messages: [{ role: 'user', content: topic }]
      })
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      const detail = redact(data.error?.message);
      const type = redact(data.error?.type);

      return Response.json({
        error: `Claude API Error V5: ${res.status} - ${type} - ${detail}`
      }, { status: 502 });
    }

    const text = (data.content || [])
      .filter(item => item.type === 'text')
      .map(item => item.text)
      .join('\n\n');

    if (!text) {
      return Response.json({
        error: 'Claude returned an empty response'
      }, { status: 502 });
    }

    return Response.json({
      simulated: false,
      provider: 'Claude',
      model,
      text
    });

  } catch (err) {
    return Response.json({
      error: `Claude diagnostic V5: ${redact(err?.message)}`
    }, { status: 502 });
  }
}
