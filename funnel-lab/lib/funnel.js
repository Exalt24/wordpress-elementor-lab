// Rules of the funnel, kept apart from the Cloudflare handlers so they run under `node --test` with no account.
export const VARIANTS = ['a', 'b'];
export const COOKIE_DAYS = 30;
const UTM_KEYS = ['utm_source', 'utm_medium', 'utm_campaign'];
const ROOMS = ['kitchen', 'bathroom', 'both'];
const LIMITS = { name: 80, email: 120, postcode: 12, utm: 60 };

export function readCookie(header, name) {
  for (const part of (header || '').split(';')) {
    const at = part.indexOf('=');
    if (at > 0 && part.slice(0, at).trim() === name) return part.slice(at + 1).trim();
  }
  return '';
}

export const cookie = (name, value) => `${name}=${value}; Path=/; Max-Age=${COOKIE_DAYS * 86400}; SameSite=Lax; Secure; HttpOnly`;

// A returning visitor keeps the version they saw; a new one gets a or b with equal chance.
export function pickVariant(cookieHeader, random = Math.random) {
  const held = readCookie(cookieHeader, 'tw_v');
  if (VARIANTS.includes(held)) return { variant: held, isNew: false };
  return { variant: random() < 0.5 ? 'a' : 'b', isNew: true };
}

const clip = (value, max) => String(value ?? '').trim().slice(0, max);

export function utmFrom(source) {
  return Object.fromEntries(UTM_KEYS.map((key) => [key, clip(source.get(key), LIMITS.utm)]));
}

export const packUtm = (utm) => encodeURIComponent(new URLSearchParams(utm).toString());

export function unpackUtm(value) {
  try { return utmFrom(new URLSearchParams(decodeURIComponent(value || ''))); } catch { return utmFrom(new URLSearchParams()); }
}

// Returns {trap: true} for a filled honeypot, {errors} for a bad submission, or {lead}.
export function cleanLead(form, cookieHeader) {
  if (clip(form.get('website'), 200)) return { trap: true };
  const lead = {
    variant: clip(form.get('variant'), 1),
    name: clip(form.get('name'), LIMITS.name),
    email: clip(form.get('email'), LIMITS.email).toLowerCase(),
    postcode: clip(form.get('postcode'), LIMITS.postcode),
    room: clip(form.get('room'), 10),
  };
  const errors = [];
  if (!VARIANTS.includes(lead.variant)) errors.push('variant');
  if (!lead.name) errors.push('name');
  if (!/^[^\s@]{1,64}@[^\s@.]{1,63}(\.[^\s@.]{1,63}){1,4}$/.test(lead.email)) errors.push('email');
  if (!lead.postcode) errors.push('postcode');
  if (!ROOMS.includes(lead.room)) errors.push('room');
  if (errors.length) return { errors };
  // The form carries the tags of the address the visitor submitted from; the cookie holds the ones they first arrived with.
  const sent = utmFrom(form);
  return { lead: { ...lead, ...(sent.utm_source ? sent : unpackUtm(readCookie(cookieHeader, 'tw_utm'))) } };
}
