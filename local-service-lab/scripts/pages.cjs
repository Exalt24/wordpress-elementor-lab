// The ten pages as plain data: a list of sections, each a list of nodes. build_site.cjs turns every node into one Elementor element.
// One h1 a page, h2 for a section, h3 inside it. The header and footer use no heading tags.
const fs = require('fs');
const path = require('path');

const site = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'wp', 'mu-plugins', 'site.json'), 'utf8'));
const B = site.business;
const C = { ink: '#12263a', accent: '#b45309', sand: '#f7f4ef', muted: '#45586b', white: '#ffffff', deep: '#12263a' };

const h = (title, tag, o = {}) => ({ w: 'heading', title, tag, ...o });
const h1 = (title, o = {}) => h(title, 'h1', { size: 44, mobile: 31, align: 'left', ...o });
const h2 = (title, o = {}) => h(title, 'h2', { size: 30, mobile: 25, ...o });
const h3 = (title, o = {}) => h(title, 'h3', { size: 21, mobile: 20, align: 'left', ...o });
const p = (html, o = {}) => ({ w: 'text', html, ...o });
const btn = (text, url, o = {}) => ({ w: 'button', text, url, ...o });
const img = (name, o = {}) => ({ w: 'image', name, ...o });
const html = (code) => ({ w: 'html', html: code });
const row = (cols) => ({ row: cols });
const col = (width, nodes, o = {}) => ({ width, nodes, ...o });
const bullets = (items) => p(`<ul>${items.map((i) => `<li>${i}</li>`).join('')}</ul>`, { color: C.muted, size: 17 });
const lead = (text, o = {}) => p(`<p>${text}</p>`, { color: C.muted, size: 19, ...o });
const centred = (text) => p(`<p style="text-align:center">${text}</p>`, { color: C.muted, size: 17 });

const LINKS = [['/property-managers/', 'Property managers'], ['/fix-and-flip/', 'Fix and flip'], ['/bathtub-refinishing/', 'Bathtubs'],
  ['/shower-refinishing/', 'Showers'], ['/countertop-refinishing/', 'Countertops'], ['/before-after/', 'Before and after'], ['/service-areas/', 'Areas']];
const anchors = () => LINKS.map(([url, name]) => `<a href="${url}">${name}</a>`).join('');

const header = { tag: 'header', bg: C.deep, pad: 12, nodes: [html(`<a class="lsl-skip" href="#content">Skip to content</a><div class="lsl-nav"><a class="lsl-brand" href="/">${B.name}</a>
<nav class="lsl-links" aria-label="Main">${anchors()}<a class="lsl-cta" href="/quote/">Get a quote</a></nav>
<details class="lsl-menu"><summary>Menu</summary><nav aria-label="Main, mobile">${anchors()}<a href="/quote/">Get a quote</a></nav></details></div>`)] };

const footer = { tag: 'footer', bg: C.deep, pad: 28, nodes: [html(`<div class="lsl-foot"><div><strong>${B.name}</strong> &middot; <a href="tel:${B.telephone}">${B.telephone_display}</a> &middot; ${B.street}, ${B.locality}</div>
<nav aria-label="Footer">${anchors()}<a href="/quote/">Quote</a></nav>
<div>A sample site for an invented business. Nothing is sold. Photos are CC0; the wear on each before picture was added in code.</div></div>
<div class="lsl-bar"><a href="tel:${B.telephone}">Call</a><a class="lsl-cta" href="/quote/">Get a quote</a></div>`)] };

const cards = (items) => row(items.map(([title, text, link]) => col(31.5, [h3(title, { color: C.ink }), p(`<p>${text}</p>${link ? `<p><a href="${link[0]}">${link[1]}</a></p>` : ''}`, { color: C.muted, size: 17 })], { bg: C.white, card: true })));

const hero = (title, text, image, buttons) => ({ bg: C.sand, pad: 48, nodes: [row([
  col(50, [h1(title, { color: C.ink }), lead(text), ...buttons]),
  col(47, [img(image)]),
])] });

const cta = (title, text, button, url) => ({ bg: C.white, pad: 56, nodes: [h2(title, { color: C.ink }), centred(text), btn(button, url)] });

const pair = (title, name) => [h2(title, { color: C.ink }), row([
  col(48.5, [img(`${name}-before`), centred('<strong>Before</strong> (wear added in code)')]),
  col(48.5, [img(name), centred('<strong>After</strong>')]),
])];

const service = ({ title, intro, image, included, steps, pairName, care, ask }) => [
  header,
  hero(title, intro, image, [btn('Request a quote', '/quote/', { align: 'left' })]),
  { bg: C.white, nodes: [h2('What is included', { color: C.ink, align: 'left' }), bullets(included)] },
  { bg: C.sand, nodes: [h2('How the work goes', { color: C.ink }), cards(steps)] },
  { bg: C.white, nodes: pair('Before and after', pairName) },
  { bg: C.sand, nodes: [h2('Looking after the new surface', { color: C.ink }), centred(care)] },
  cta(ask, 'Homeowners fill in four fields. Property managers and investors can add dates and unit counts.', 'Get a quote', '/quote/'),
  footer,
];

const steps = (first, second, third) => [['1. Clean and repair', first], ['2. Bond', second], ['3. Topcoat', third]];

const PAGES = {
  home: [
    header,
    hero('Vacant units, ready to use the next morning', 'Bathtub, shower and countertop refinishing for apartment turnovers and pre-listing refreshes. We coat today, and the unit is usable tomorrow morning.',
      'bathtub-white-tub', [btn('Get a turnover quote', '/quote/?lead=property_manager', { align: 'left' }), btn('I am a homeowner', '/quote/?lead=homeowner', { align: 'left', quiet: true })]),
    { bg: C.white, nodes: [h2('Built around your turnover date', { color: C.ink }), cards([
      ['One visit a surface', 'The tub, shower or counter is cleaned, repaired and coated in one visit while the unit is empty.'],
      ['Ready the next morning', 'The coating cures overnight, so cleaners and new residents are not held up for days.'],
      ['One quote for a list', 'Send every unit that turns this month and get one quote with a line for each.'],
    ])] },
    { bg: C.sand, nodes: [h2('Who we work for', { color: C.ink }), cards([
      ['Property managers', 'Fast turns on vacant units, a fixed return time and quotes by the unit.', ['/property-managers/', 'Turnover refinishing']],
      ['Fix and flip investors', 'Refresh tubs and counters before listing without paying to replace them.', ['/fix-and-flip/', 'Project quotes']],
      ['Homeowners', 'One bathtub or a kitchen counter, with a short quote form and no sales visit needed to start.', ['/quote/?lead=homeowner', 'Ask for a quote']],
    ])] },
    { bg: C.white, nodes: [h2('What we refinish', { color: C.ink }), row([
      col(31.5, [img('bathtub-faucet', { height: 220 }), h3('Bathtubs', { color: C.ink }), p('<p><a href="/bathtub-refinishing/">Bathtub refinishing</a></p>', { size: 17 })]),
      col(31.5, [img('shower-glass', { height: 220 }), h3('Showers', { color: C.ink }), p('<p><a href="/shower-refinishing/">Shower and tile refinishing</a></p>', { size: 17 })]),
      col(31.5, [img('counter-kitchen', { height: 220 }), h3('Countertops', { color: C.ink }), p('<p><a href="/countertop-refinishing/">Countertop refinishing</a></p>', { size: 17 })]),
    ])] },
    cta('Have a unit turning this week?', 'Tell us the date it has to be ready.', 'Get a turnover quote', '/quote/?lead=property_manager'),
    footer,
  ],
  'property-managers': [
    header,
    hero('Refinishing for apartment turnovers', 'Keep the tub and the counter, and keep your move-in date. Work is booked into the vacant window and the unit comes back the next morning.',
      'bathtub-unit', [btn('Quote my units', '/quote/?lead=property_manager', { align: 'left' })]),
    { bg: C.white, nodes: [h2('What you can plan around', { color: C.ink }), cards([
      ['A return time', 'A surface coated today is usable the next morning, so the cleaning crew can be booked before we arrive.'],
      ['Quotes by the unit', 'One quote lists each unit and surface, which makes approval and cost coding simple.'],
      ['Vacant-unit scheduling', 'Tell us the move-out and move-in dates and the visit goes between them.'],
    ])] },
    { bg: C.sand, nodes: [h2('A turnover in three steps', { color: C.ink }), cards([
      ['1. Send the list', 'Unit numbers, surfaces and the date each one has to be ready. Photos help but are not required.'],
      ['2. Approve the quote', 'You get one written quote with a line for every surface.'],
      ['3. Get the units back', 'We coat on the booked day and the unit is ready the next morning.'],
    ])] },
    { bg: C.white, nodes: [h2('Questions property managers ask', { color: C.ink }),
      h3('Can the unit be cleaned the same day?', { color: C.ink }), p('<p>Clean the rest of the unit before or during the visit, and leave the coated surface alone until the next morning.</p>', { color: C.muted, size: 17 }),
      h3('Do you need the water off?', { color: C.ink }), p('<p>The surface has to stay dry overnight, so a tub or shower is not used until the next morning.</p>', { color: C.muted, size: 17 }),
      h3('What if a tub is badly chipped?', { color: C.ink }), p('<p>Chips and light rust are filled before coating. A tub that leaks or flexes needs a plumber first, and the quote says so.</p>', { color: C.muted, size: 17 })] },
    cta('Send us this month\u2019s turns', 'One form covers a whole list of units.', 'Quote my units', '/quote/?lead=property_manager'),
    footer,
  ],
  'fix-and-flip': [
    header,
    hero('Refresh tubs and counters before you list', 'Refinishing keeps the fixture where it is, so there is no tear-out, no plumbing work and no new surround to buy before the listing photos.',
      'counter-island', [btn('Request a project quote', '/quote/?lead=flipper', { align: 'left' })]),
    { bg: C.white, nodes: [h2('Where it pays off before listing', { color: C.ink }), cards([
      ['Tubs and surrounds', 'A yellowed or chipped tub is the first thing buyers see in a bathroom photo.'],
      ['Showers', 'Stained grout and a dated tile colour can be coated instead of torn out.'],
      ['Countertops', 'Burns, stains and an old laminate colour are repaired and coated in a new one.'],
    ])] },
    { bg: C.sand, nodes: [h2('One quote for the whole house', { color: C.ink, align: 'left' }), bullets([
      'List every tub, shower and counter in the property',
      'Give the date the photographer or the listing needs it',
      'Get one written price for the project, with a line for each surface',
    ])] },
    { bg: C.white, nodes: pair('A kitchen counter, before and after', 'counter-kitchen') },
    cta('Listing soon?', 'Send the listing date with the quote request.', 'Request a project quote', '/quote/?lead=flipper'),
    footer,
  ],
  'bathtub-refinishing': service({
    title: 'Bathtub refinishing', intro: 'A new gloss surface over a worn, stained or chipped bathtub, done in place and ready the next morning.', image: 'bathtub-faucet',
    included: ['Removal of soap film and old caulk', 'Filling chips and light rust spots', 'Sanding and a bonding primer', 'A gloss topcoat sprayed in an even film', 'New caulk at the wall and floor'],
    steps: steps('The tub is scrubbed, etched or sanded, and chips are filled flush.', 'A bonding primer goes on so the new finish holds to the old enamel.', 'The colour is sprayed in thin coats and left to cure overnight.'),
    pairName: 'bathtub-unit', care: 'Use a soft cloth and a mild liquid cleaner. Skip abrasive powders and suction mats, which wear the gloss.', ask: 'Ask for a bathtub quote',
  }),
  'shower-refinishing': service({
    title: 'Shower and tile refinishing', intro: 'Tile, grout and pan coated as one surface, so a stained or dated shower looks clean again without a tear-out.', image: 'shower-glass',
    included: ['Removal of soap film and mildew from grout', 'Repair of loose grout and chipped tile', 'A bonding primer for glazed tile', 'A topcoat over walls and pan', 'New caulk at corners and fixtures'],
    steps: steps('Grout lines are cleaned out and repaired, and fixtures are masked.', 'Glazed tile gets a bonding primer so the coating does not peel.', 'Walls and pan are sprayed, then left dry overnight.'),
    pairName: 'shower-stall', care: 'Let the shower dry between uses and clean with a soft sponge and a mild cleaner.', ask: 'Ask for a shower quote',
  }),
  'countertop-refinishing': service({
    title: 'Countertop refinishing', intro: 'Kitchen and vanity counters repaired and coated in a new colour, with the cabinets and sink left in place.', image: 'counter-kitchen',
    included: ['Degreasing and sanding', 'Filling burns, chips and seams', 'A bonding primer', 'A colour coat, speckled or solid', 'A clear protective top layer'],
    steps: steps('Grease is removed and damage is filled and sanded level.', 'Primer ties the new finish to laminate, tile or cultured marble.', 'Colour and a clear layer are sprayed and cured overnight.'),
    pairName: 'counter-kitchen', care: 'Use a cutting board and a trivet. Wipe with a mild cleaner and avoid scouring pads.', ask: 'Ask for a countertop quote',
  }),
  'before-after': [
    header,
    { bg: C.sand, pad: 48, nodes: [h1('Before and after', { color: C.ink, align: 'center' }), centred('A sample gallery. Each pair is one photograph: the before copy has stains, rust and chips painted on in code.')] },
    { bg: C.white, nodes: pair('Bathtub and surround', 'bathtub-unit') },
    { bg: C.sand, nodes: pair('Tiled shower', 'shower-stall') },
    { bg: C.white, nodes: pair('Kitchen countertop', 'counter-kitchen') },
    cta('Want this for your unit?', 'Tell us what needs refinishing.', 'Get a quote', '/quote/'),
    footer,
  ],
  'service-areas': [
    header,
    { bg: C.sand, pad: 48, nodes: [h1('Service areas', { color: C.ink, align: 'center' }), centred('Six invented towns stand in for a real service area.')] },
    { bg: C.white, nodes: [h2('Where the crews work', { color: C.ink }), cards(B.areas.slice(0, 3).map((town) => [town, `Bathtub, shower and countertop refinishing for units and homes in ${town}.`])),
      cards(B.areas.slice(3).map((town) => [town, `Bathtub, shower and countertop refinishing for units and homes in ${town}.`]))] },
    { bg: C.sand, nodes: [h2('Just outside these towns?', { color: C.ink }), centred('Send the ZIP code with the quote request and we will say whether the visit can be booked.'), btn('Check my ZIP code', '/quote/')] },
    footer,
  ],
  quote: [
    header,
    { bg: C.sand, pad: 36, nodes: [row([
      col(40, [h1('Request a quote', { color: C.ink }), lead('Pick who you are. Homeowners fill in four fields. Property managers and investors can add dates and counts, which are optional.')]),
      col(56, [html('__FORM__')]),
    ])] },
    { bg: C.white, pad: 40, nodes: [h2('What happens next', { color: C.ink }), cards([
      ['1. Your request is sorted', 'It goes to the queue for your kind of job: turnovers, investor projects or homes.'],
      ['2. You get a written quote', 'One line for each surface, with any repair it needs first.'],
      ['3. You pick the day', 'The unit or room is ready the morning after the visit.'],
    ])] },
    footer,
  ],
  'thank-you': [
    header,
    { bg: C.sand, pad: 100, nodes: [h1('Your request is in', { color: C.ink, align: 'center' }),
      html('<p id="lsl-next" style="text-align:center;font-size:19px;color:#45586b">This is a sample site for an invented business, so no visit will be booked.</p><script>(function(){var m={property_manager:"It is marked for the turnover desk.",flipper:"It is marked for investor projects.",homeowner:"It is marked as a home request."}[new URLSearchParams(location.search).get("lead")];if(m){var e=document.getElementById("lsl-next");e.textContent=m+" "+e.textContent;}})();</script>'),
      btn('Back to the home page', '/')] },
    footer,
  ],
};

module.exports = { PAGES, C };
