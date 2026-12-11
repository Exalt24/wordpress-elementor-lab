# Theme file by file

Everything is in [`enquiry-theme/`](../enquiry-theme/). Nothing in it came from the page builder.

| File | What it does |
|---|---|
| `theme.json`, `fields.json` | Theme settings. Six brand colours, a font stack choice and the content width and corner radius are fields, so a marketer changes the look in the theme settings and never in code |
| `css/main.css` | Processed as HubL: the fields above become CSS custom properties. Mobile first, base rules are the phone layout and `min-width` queries add the wide one. Restyles the forms embed's `hsfc-` classes, and holds the blog styles |
| `js/main.js` | Mobile menu button with `aria-expanded`, Escape to close, and focus moved to the target of an in page link |
| `templates/layouts/base.html` | Base layout: `lang`, skip link, `main` landmark, `standard_header_includes` (canonical, Open Graph, tracking), page title and meta description from the page's own settings, with a title fallback for blog listing pages |
| `templates/home.html` | Home page: hero, feature grid, testimonials, FAQ, booking form, all as drag and drop sections with defaults set in the template |
| `templates/landing-page.html` | Lead capture page. Swaps the menu for the brand and a Call button, puts the form directly under the hero, overrides module defaults with `module_attribute` |
| `templates/services.html` | Services listing: a text only heading, then cards read from a HubDB table, then the form |
| `templates/blog-listing.html`, `templates/blog-post.html` | The two blog templates: a listing with post cards and pagination, and a post page with author, date and a back link |
| `templates/partials/*.html` | Header, minimal landing header and footer as global partials, so each is edited once for every page |
| `modules/hero.module` | Eyebrow, heading level choice (one `h1` per page), intro, two buttons, repeatable reassurance points, image with alt text or the bundled SVG, three background tones |
| `modules/cta-form.module` | Heading, copy, numbered next steps and a HubSpot form field. Renders the form with the HubL `{% form %}` tag, and says so on the page when no form is chosen |
| `modules/testimonials.module` | Repeatable quotes in `figure`, `blockquote` and `figcaption`, with a field for the sample content notice |
| `modules/feature-grid.module` | Two to six cards with a preset SVG icon each, a column count field (2, 3, 4) and an optional link |
| `modules/faq.module` | Accessible accordion (buttons, `aria-expanded`, `aria-controls`, arrow keys, Home and End). Every answer is visible if JavaScript fails. Writes FAQPage JSON-LD from the same items |
| `modules/services-list.module` | Reads `hubdb_table_rows()` for a table named in a field and lists the rows; the empty table has its own message |
| `modules/site-header.module`, `modules/site-footer.module` | Menu, call to action and phone; business details that also feed the organisation JSON-LD (type `Physiotherapy`) |
| [`hubdb/northbank_services.json`](../hubdb/northbank_services.json) | The HubDB table behind the services page: 6 invented services |
