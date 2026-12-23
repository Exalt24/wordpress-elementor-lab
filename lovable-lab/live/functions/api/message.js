// Stores one message from the bakery contact form in D1 and sends the visitor back to the form.
export async function onRequestPost({ request, env }) {
  let form;
  try { form = await request.formData(); } catch { return new Response('Expected a form submission', { status: 400 }); }
  const field = (name, max) => String(form.get(name) ?? '').trim().slice(0, max);
  const name = field('your-name', 80);
  const email = field('your-email', 120);
  const message = field('your-message', 2000);
  if (!name || !message || !/^[^\s@]{1,64}@[^\s@.]{1,63}(\.[^\s@.]{1,63}){1,4}$/.test(email)) {
    return new Response('Please fill in your name, a valid email and a message', { status: 422 });
  }
  await env.DB.prepare('INSERT INTO bakery_messages (name, email, message) VALUES (?, ?, ?)').bind(name, email, message).run();
  return Response.redirect(new URL('/?sent=1#contact', request.url), 303);
}
