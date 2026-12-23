import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanLead, packUtm, pickVariant, utmFrom } from '../lib/funnel.js';

const form = (over = {}) => new URLSearchParams({ name: 'Sample Person', email: 'Sample@Example.com', postcode: '1011 AB', room: 'kitchen', variant: 'b', ...over });

test('a new visitor is split on the random draw and a returning one keeps the version', () => {
  assert.deepEqual(pickVariant('', () => 0.2), { variant: 'a', isNew: true });
  assert.deepEqual(pickVariant(null, () => 0.7), { variant: 'b', isNew: true });
  assert.deepEqual(pickVariant('x=1; tw_v=b', () => 0.1), { variant: 'b', isNew: false });
  assert.equal(pickVariant('tw_v=zzz', () => 0.1).isNew, true);
});

test('a lead keeps its version and the tags the form sent', () => {
  const { lead } = cleanLead(form({ utm_source: 'google', utm_medium: 'cpc' }), '');
  assert.equal(lead.variant, 'b');
  assert.equal(lead.email, 'sample@example.com');
  assert.equal(lead.utm_source, 'google');
});

test('the first-arrival cookie fills the source when the form has none', () => {
  const held = `tw_utm=${packUtm(utmFrom(new URLSearchParams('utm_source=meta&utm_campaign=spring')))}`;
  const { lead } = cleanLead(form(), held);
  assert.equal(lead.utm_source, 'meta');
  assert.equal(lead.utm_campaign, 'spring');
  assert.equal(cleanLead(form(), 'tw_utm=%E0%A4%A').lead.utm_source, '');
});

test('bad submissions are refused and the honeypot is dropped', () => {
  assert.deepEqual(cleanLead(form({ email: 'nope', variant: 'c' }), '').errors, ['variant', 'email']);
  assert.deepEqual(cleanLead(form({ name: ' ', postcode: '', room: 'garage' }), '').errors, ['name', 'postcode', 'room']);
  assert.deepEqual(cleanLead(form({ website: 'http://spam' }), ''), { trap: true });
  assert.equal(cleanLead(form({ name: 'x'.repeat(500) }), '').lead.name.length, 80);
});
