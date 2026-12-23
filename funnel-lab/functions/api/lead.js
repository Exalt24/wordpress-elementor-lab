// Stores one form submission with the page version and campaign source, then sends the visitor to the thank-you page.
import { cleanLead } from '../../lib/funnel.js';

export async function onRequestPost({ request, env }) {
  let form;
  try { form = await request.formData(); } catch { return new Response('Expected a form submission', { status: 400 }); }
  const { trap, errors, lead } = cleanLead(form, request.headers.get('Cookie'));
  const done = Response.redirect(new URL(lead ? `/thank-you/?v=${lead.variant}` : '/thank-you/', request.url), 303);
  if (trap) return done;
  if (errors) return new Response(`Please check: ${errors.join(', ')}`, { status: 422 });
  await env.DB.prepare('INSERT INTO leads (variant, utm_source, utm_medium, utm_campaign, name, email, postcode, room) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
    .bind(lead.variant, lead.utm_source, lead.utm_medium, lead.utm_campaign, lead.name, lead.email, lead.postcode, lead.room).run();
  return done;
}
