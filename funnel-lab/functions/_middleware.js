// Remembers the campaign tags a visitor first arrived with, so a lead keeps its source after they click from the home page to the form.
import { cookie, packUtm, utmFrom } from '../lib/funnel.js';

export async function onRequest(context) {
  const response = await context.next();
  const utm = utmFrom(new URL(context.request.url).searchParams);
  if (context.request.method !== 'GET' || !utm.utm_source) return response;
  const tagged = new Response(response.body, response);
  tagged.headers.append('Set-Cookie', cookie('tw_utm', packUtm(utm)));
  return tagged;
}
