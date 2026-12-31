// Rules of the quote form, kept apart from the Cloudflare handler so they run under `node --test` with no account.
// The lead type the visitor picks decides the queue the request is filed under.
export const ROUTES = { homeowner: 'residential', property_manager: 'turnover-desk', flipper: 'investor-projects' };
const SURFACES = ['bathtub', 'shower', 'countertop', 'several'];
// Only the fields a lead type is shown are kept for it, so a stray company name never turns a home request into a business one.
const EXTRAS = { homeowner: [], property_manager: ['company', 'units', 'ready_date'], flipper: ['units', 'ready_date'] };

const clip = (value, max) => String(value ?? '').trim().slice(0, max);

// Returns {trap: true} for a filled honeypot, {errors} for a bad submission, or {lead}.
export function cleanLead(form) {
  if (clip(form.get('website'), 200)) return { trap: true };
  const lead = {
    lead_type: clip(form.get('lead_type'), 30),
    name: clip(form.get('name'), 80),
    phone: clip(form.get('phone'), 30),
    zip: clip(form.get('zip'), 10),
    surface: clip(form.get('surface'), 20),
    email: clip(form.get('email'), 120).toLowerCase(),
    notes: clip(form.get('notes'), 1000),
    company: '',
    units: '',
    ready_date: '',
  };
  const errors = [];
  if (!Object.hasOwn(ROUTES, lead.lead_type)) errors.push('lead type');
  if (!lead.name) errors.push('name');
  if (lead.phone.replace(/\D/g, '').length < 7) errors.push('phone');
  if (!/^\d{5}(-\d{4})?$/.test(lead.zip)) errors.push('ZIP code');
  if (!SURFACES.includes(lead.surface)) errors.push('what needs refinishing');
  if (lead.email && !/^[^\s@]{1,64}@[^\s@.]{1,63}(\.[^\s@.]{1,63}){1,4}$/.test(lead.email)) errors.push('email');
  if (errors.length) return { errors };
  const extras = EXTRAS[lead.lead_type];
  if (extras.includes('company')) lead.company = clip(form.get('company'), 120);
  // The optional business fields never refuse a lead: a value that is not a count or a date is left empty.
  const units = clip(form.get('units'), 4);
  if (extras.includes('units') && /^[1-9]\d{0,2}$/.test(units)) lead.units = units;
  const date = clip(form.get('ready_date'), 10);
  if (extras.includes('ready_date') && /^\d{4}-\d{2}-\d{2}$/.test(date)) lead.ready_date = date;
  return { lead: { ...lead, route: ROUTES[lead.lead_type] } };
}
