// The 50/50 split: one address, two Elementor pages. The version is chosen here, before any HTML is sent, so the page never flickers.
// A new visitor is counted once in `visits`, which is the denominator of each version's conversion rate.
import { cookie, pickVariant, readCookie, unpackUtm, utmFrom } from '../lib/funnel.js';

export async function onRequestGet(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const cookies = request.headers.get('Cookie');
  const { variant, isNew } = pickVariant(cookies);
  const page = await env.ASSETS.fetch(new URL(`/lp-${variant}/`, url));
  const response = new Response(page.body, page);
  response.headers.set('Cache-Control', 'private, no-store');
  response.headers.delete('ETag');
  response.headers.set('X-Page-Variant', variant);
  if (isNew) {
    response.headers.append('Set-Cookie', cookie('tw_v', variant));
    const sent = utmFrom(url.searchParams);
    const source = sent.utm_source || unpackUtm(readCookie(cookies, 'tw_utm')).utm_source;
    context.waitUntil(env.DB.prepare('INSERT INTO visits (variant, utm_source) VALUES (?, ?)').bind(variant, source).run());
  }
  return response;
}
