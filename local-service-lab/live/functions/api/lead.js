// Stores one quote request in D1 with its lead type, queue and campaign source, then sends the visitor to the thank-you page.
import { readCookie, unpackUtm, utmFrom } from '../../../../funnel-lab/lib/funnel.js';
import { cleanLead } from '../../lib/lead.js';

export async function onRequestPost({ request, env }) {
  let form;
  try { form = await request.formData(); } catch { return new Response('Expected a form submission', { status: 400 }); }
  const { trap, errors, lead } = cleanLead(form);
  const done = Response.redirect(new URL(lead ? `/thank-you/?lead=${lead.lead_type}` : '/thank-you/', request.url), 303);
  if (trap) return done;
  if (errors) return new Response(`Please check: ${errors.join(', ')}`, { status: 422 });
  const sent = utmFrom(form);
  const utm = sent.utm_source ? sent : unpackUtm(readCookie(request.headers.get('Cookie'), 'tw_utm'));
  const row = { ...lead, ...utm };
  const columns = ['lead_type', 'route', 'name', 'phone', 'email', 'zip', 'surface', 'company', 'units', 'ready_date', 'notes', 'utm_source', 'utm_medium', 'utm_campaign'];
  await env.DB.prepare(`INSERT INTO leads (${columns.join(', ')}) VALUES (${columns.map(() => '?').join(', ')})`)
    .bind(...columns.map((column) => row[column])).run();
  return done;
}
