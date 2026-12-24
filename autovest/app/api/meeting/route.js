import { createHash, timingSafeEqual } from 'node:crypto';
import { ROLES } from '../../../lib/data';

export const runtime = 'nodejs';
export const maxDuration = 60;

const hash = v =>
  createHash('sha256').update(v || '').digest();

export async function POST(req) {
  const b = await req.json().catch(() => ({}));
  const topic = String(b.topic || '').trim().slice(0, 500);
  const zh = b.lang === 'zh';

  const who = ROLES.filter(
    r => Array.isArray(b.ids) && b.ids.includes(r.id)
  );

  if (!topic || !who.length) {
    return Response.json(
      { error: 'Topic and attendees required' },
      { status: 400 }
    );
  }

  const {
    AI_API_KEY: key,
    AI_MODEL: model,
    APP_ACCESS_CODE: code
  } = process.env;

  if (
    !code ||
    !timingSafeEqual(
      hash(req.headers.get('x-access-code')),
      hash(code)
    )
  ) {
    return Response.json(
      { error: 'Wrong or missing access code / 访问码错误' },
      { status: 401 }
    );
  }

  if (!key || !model) {
    return Response.json(
      { error: 'Missing AI configuration' },
      { status: 503 }
    );
  }

  const cleanKey = key.trim();

  const keyCheck = {
    length: cleanKey.length,
    validPrefix: cleanKey.startsWith('sk-ant-'),
    hasWhitespace: /\s/.test(cleanKey),
    hasNonASCII: /[^\x21-\x7E]/.test(cleanKey),
    hasInvalidChars: /[^a-zA-Z0-9_-]/.test(cleanKey)
  };

  if (
    !keyCheck.validPrefix ||
    keyCheck.hasWhitespace ||
    keyCheck.hasNonASCII ||
    keyCheck.hasInvalidChars
  ) {
    return Response.json({
      error: 'API KEY FORMAT V4: ' + JSON.stringify(keyCheck)
    }, { status: 502 });
  }


  const system = `
You are the AUTOVEST AI CAPITAL investment committee.
Language: ${zh ? 'Chinese' : 'English'}.
Participants: ${who.map(r => zh ? r.zh : r.en).join(', ')}.

Each participant must provide an independent opinion.
Discuss opportunities, risks and risk management.
Finish with a committee conclusion.
You have no live market data.
Do not invent prices, news or financial figures.
Paper trading only.
Not financial advice.
`;

  try {
    const res = await fetch(
      'https://api.anthropic.com/v1/messages',
      {
        method: 'POST',
        signal: AbortSignal.timeout(45000),
        headers: {
          'content-type': 'application/json',
          'x-api-key': key.trim(),
          'anthropic-version': '2023-06-01'
        },
        body: JSON.stringify({
          model: model.trim(),
          max_tokens: 3000,
          system,
          messages: [
            {
              role: 'user',
              content: topic
            }
          ]
        })
      }
    );

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      const type = String(
        data.error?.type || 'unknown_error'
      ).replace(/[^a-zA-Z0-9_-]/g, '');

      console.error('Claude HTTP error:', res.status, type);

      const detail = String(data.error?.message || 'No details')
  .split(key.trim()).join('[REDACTED]')
  .replace(/sk-ant-[a-zA-Z0-9_-]+/g, '[REDACTED]')
  .slice(0, 500);

return Response.json({
  error: `Claude API Error: ${res.status} - ${type} - ${detail}`
}, {status:502});


    const text = (data.content || [])
      .filter(item => item.type === 'text')
      .map(item => item.text)
      .join('\n\n');

    if (!text) {
      return Response.json(
        { error: 'Claude returned an empty response' },
        { status: 502 }
      );
    }

    return Response.json({
      simulated: false,
      provider: 'Claude',
      model,
      text
    });

  } catch (err) {
    const type = err?.name || 'UnknownError';
    const cause = err?.cause?.code || 'NO_CAUSE_CODE';

    const message = String(err?.message || 'Unknown')
      .split(key.trim()).join('[REDACTED]')
      .split(code).join('[REDACTED]')
      .replace(/sk-ant-[a-zA-Z0-9_-]+/g, '[REDACTED]')
      .slice(0, 300);

    console.error('Claude diagnostic:', {
      type,
      cause,
      message
    });

    return Response.json(
      {
        error: `Claude diagnostic V3: ${type} / ${cause} / ${message}`
      },
      { status: 502 }
    );
  }
}
