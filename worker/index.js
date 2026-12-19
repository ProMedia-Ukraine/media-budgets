// Воркер budgets.promedia.report: статичні файли + /api/ask (див. ask.js).
import { ask } from './ask.js';

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/api/ask') {
      try { return await ask(request, env); } catch (e) { return new Response(JSON.stringify({ error: 'internal', message: 'Сталася помилка. Спробуйте пізніше.' }), { status: 500, headers: { 'content-type': 'application/json; charset=utf-8' } }); }
    }
    return env.ASSETS.fetch(request);
  },
};
