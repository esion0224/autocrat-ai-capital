import { db } from '../../../lib/supabase';

export const dynamic = 'force-dynamic';

export async function GET() {
  const e = process.env;
  let supabase = false;
  let diagnostic = 'NOT_TESTED';

  try {
    if (!e.SUPABASE_URL) {
      diagnostic = 'MISSING_URL';
    } else if (!e.SUPABASE_SERVICE_ROLE_KEY) {
      diagnostic = 'MISSING_KEY';
    } else {
      const c = db();

      if (!c) {
        diagnostic = 'CLIENT_NOT_CREATED';
      } else {
        const { error, status } = await c
          .from('employees')
          .select('id')
          .limit(1);

        supabase = !error;
        diagnostic = error
          ? 'HTTP_' + status + '_' +
            String(error.code || 'UNKNOWN')
              .replace(/[^a-zA-Z0-9_]/g, '')
              .slice(0, 30)
          : 'CONNECTED';
      }
    }
  } catch {
    diagnostic = 'CONNECTION_EXCEPTION';
  }

  return Response.json({
    ai: !!(e.AI_BASE_URL && e.AI_API_KEY && e.AI_MODEL),
    accessCode: !!e.APP_ACCESS_CODE,
    supabase,
    diagnostic
  });
}
