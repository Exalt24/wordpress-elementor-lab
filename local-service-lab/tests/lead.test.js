// node --test local-service-lab/tests/lead.test.js
const test = require('node:test');
const assert = require('node:assert');
const load = import('../live/lib/lead.js');

const base = { lead_type: 'homeowner', name: 'Sam Sample', phone: '(555) 010-0199', zip: '00000', surface: 'bathtub' };
const form = (fields) => new URLSearchParams({ ...base, ...fields });
const business = { company: 'Sample Court Apartments', units: '12', ready_date: '2027-01-15' };

test('each lead type goes to its own queue', async () => {
  const { cleanLead } = await load;
  const route = (lead_type) => cleanLead(form({ lead_type })).lead.route;
  assert.deepStrictEqual(['homeowner', 'property_manager', 'flipper'].map(route), ['residential', 'turnover-desk', 'investor-projects']);
});

test('four fields are enough, with no email', async () => {
  const { cleanLead } = await load;
  const { lead, errors } = cleanLead(form({}));
  assert.strictEqual(errors, undefined);
  assert.strictEqual(lead.email, '');
});

test('a business field is kept only for the type that was shown it', async () => {
  const { cleanLead } = await load;
  const kept = (lead_type) => { const { company, units, ready_date } = cleanLead(form({ ...business, lead_type })).lead; return [company, units, ready_date]; };
  assert.deepStrictEqual(kept('property_manager'), ['Sample Court Apartments', '12', '2027-01-15']);
  assert.deepStrictEqual(kept('flipper'), ['', '12', '2027-01-15']);
  assert.deepStrictEqual(kept('homeowner'), ['', '', '']);
});

test('a bad optional value is dropped, not refused', async () => {
  const { cleanLead } = await load;
  const { lead } = cleanLead(form({ lead_type: 'property_manager', units: '-4', ready_date: 'soon' }));
  assert.deepStrictEqual([lead.units, lead.ready_date], ['', '']);
});

test('each missing or bad required value is named', async () => {
  const { cleanLead } = await load;
  for (const [field, value, said] of [['lead_type', 'agent', 'lead type'], ['lead_type', 'toString', 'lead type'], ['name', ' ', 'name'],
    ['phone', '12', 'phone'], ['zip', 'ABCDE', 'ZIP code'], ['surface', 'roof', 'what needs refinishing'], ['email', 'nope', 'email']]) {
    assert.deepStrictEqual(cleanLead(form({ [field]: value })).errors, [said], `${field}=${value}`);
  }
});

test('a filled honeypot is dropped', async () => {
  const { cleanLead } = await load;
  assert.deepStrictEqual(cleanLead(form({ website: 'http://spam.example' })), { trap: true });
});
