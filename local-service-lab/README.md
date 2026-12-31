# Local service site in Elementor, with quote routing by lead type

A ten page site for Quillstone Refinishing, a sample bathtub, shower and countertop refinishing brand. The pages are built in free Elementor on WordPress, exported as static files and served by Cloudflare Pages, where the quote form is filed by lead type.

Live: https://quillstone-refinishing.pages.dev

![The live home page at desktop and phone width](docs/home.png)

## Pages

[Home](https://quillstone-refinishing.pages.dev/) (vacant-unit turnover speed first), [Property managers](https://quillstone-refinishing.pages.dev/property-managers/), [Fix and flip investors](https://quillstone-refinishing.pages.dev/fix-and-flip/), [Bathtub](https://quillstone-refinishing.pages.dev/bathtub-refinishing/), [Shower](https://quillstone-refinishing.pages.dev/shower-refinishing/) and [Countertop](https://quillstone-refinishing.pages.dev/countertop-refinishing/) refinishing, [Before and after](https://quillstone-refinishing.pages.dev/before-after/), [Service areas](https://quillstone-refinishing.pages.dev/service-areas/), [Quote](https://quillstone-refinishing.pages.dev/quote/) and a thank-you page.

## How a quote request is routed

| The visitor picks | Extra fields shown, all optional | Filed under |
|---|---|---|
| Homeowner (picked by default) | none | `residential` |
| Property manager | company or community, units to turn, move-in date | `turnover-desk` |
| Flipper or investor | properties in the project, planned listing date | `investor-projects` |

- A homeowner fills in four fields: name, phone, ZIP code and what needs refinishing. Email and notes are optional.
- The required fields are the same for all three, so a business lead is never held back by a field it left empty.
- The buttons on the property manager and investor pages open the form with that type already picked (`/quote/?lead=property_manager`).
- `live/functions/api/lead.js` checks the submission, drops honeypot entries and stores the lead in Cloudflare D1 with its type, queue and campaign source, then shows the thank-you page. `live/lib/lead.js` holds the rules, and a field the type was never shown is not stored.

## Speed and search basics

- Photos are WebP with alt text set in the WordPress media library, and each library entry records the source size, the WebP size and the licence.
- One `h1` a page, `h2` for a section, `h3` inside it. The header and footer use no heading tags.
- `wp/mu-plugins/local-service.php` writes the title, meta description, canonical address, Open Graph tags and JSON-LD (`LocalBusiness` on every page, `Service` on the three service pages) from one file, `wp/mu-plugins/site.json`.
- The same plugin drops Elementor's front end scripts, jQuery and web fonts for visitors, since no widget on these pages needs them.
- The export adds `sitemap.xml` and `robots.txt`.

## Checked

`python local-service-lab/scripts/check_site.py` reads all ten pages and fails on a missing, second, empty or skipped-level heading, a picture without alt text, WebP or a size, a missing or wrong title, description, canonical address or viewport, a missing `<main>` landmark or jump link target, or JSON-LD that does not parse or lacks the business name, phone, address or service areas. `scripts/publish.py` runs it and does not deploy when it fails.

On the live site on 2026-12-31 the check passed on all ten pages, and every page loaded at 1280 and 390 pixels wide with no failed request, broken picture or sideways scroll. The quote form was then sent once as each lead type through the real page, and the three rows read back from D1 carried these queues ([docs/live_run.txt](docs/live_run.txt)):

| Sent as | Filed under |
|---|---|
| `homeowner` | `residential` |
| `property_manager` | `turnover-desk` |
| `flipper` | `investor-projects` |

Lighthouse 13.9.1, mobile, against the live addresses on 2026-12-31, median of three runs each ([docs/lighthouse_mobile.json](docs/lighthouse_mobile.json) keeps every run):

| Page | Performance | Accessibility | Best practices | SEO |
|---|---|---|---|---|
| Home | 100 | 100 | 100 | 100 |
| Quote | 100 | 100 | 100 | 100 |
| Before and after | 100 | 100 | 100 | 100 |

`python local-service-lab/scripts/lighthouse_median.py <out.json> 3 <url>` repeats it.

## Run it

```
pip install pillow
python local-service-lab/scripts/photos.py                 # download the photos, paint the "before" copies, write WebP
python local-service-lab/scripts/setup.py                  # local WordPress, Elementor, media library, page shells
node local-service-lab/scripts/build_site.cjs ./shots      # build and publish the pages in the Elementor editor
python local-service-lab/scripts/publish.py                # export, check and deploy
python local-service-lab/scripts/setup.py --down           # remove the local WordPress
node --test local-service-lab/tests/lead.test.js
python local-service-lab/tests/test_check_site.py
node local-service-lab/scripts/live_check.cjs ./shots      # every live page, and one quote request per lead type
```

To deploy under another account, create a D1 database, put its id in `live/wrangler.toml`, run `wrangler d1 execute <name> --remote --file schema.sql` from `live/`, and set `public_url` in `wp/mu-plugins/site.json`.

## Photos

All photos are CC0. The Wikimedia Commons and StockSnap ones say so on their own sites, and the rawpixel ones are listed as CC0 in the Openverse index. The addresses are in [photos/sources.json](photos/sources.json).

| File | Title and author |
|---|---|
| `bathtub-unit` | [Phoenix bathroom Residence Inn Marriott hotel with towels and shower](https://commons.wikimedia.org/wiki/File:Phoenix_bathroom_Residence_Inn_Marriott_hotel_with_towels_and_shower.JPG), Tomwsulcer |
| `shower-stall` | [Renmark Hotel Museum 20250717-141228](https://commons.wikimedia.org/wiki/File:Renmark_Hotel_Museum_20250717-141228.jpg), RegionVisitor90 |
| `counter-kitchen` | [Free white kitchen interior design](https://www.rawpixel.com/image/5919940/photo-image-light-public-domain-shadow), rawpixel |
| `bathtub-faucet` | [Free white bathtub image](https://www.rawpixel.com/image/5927358/photo-image-light-public-domain-shadow), rawpixel |
| `bathtub-white-tub` | [Free bathtub photo](https://www.rawpixel.com/image/5925131/photo-image-public-domain-room-interior), rawpixel |
| `shower-glass` | [Modern Bathroom](https://stocksnap.io/photo/modern-bathroom-SX2H0BU5EG), Travel Adventures |
| `counter-island` | [Modern white kitchen interior](https://www.rawpixel.com/image/6042749/photo-image-public-domain-minimal-house), rawpixel |

## Scope

- Quillstone is a sample brand: its towns, street address and phone number are sample data, and nothing is sold. The wear on each "before" picture was painted onto the same photo in code.
- Requests are stored in D1. No email or CRM notification is connected.
- Only free Elementor widgets are used. The header, footer and quote form are HTML widgets.
- The form has a honeypot field and no rate limit.
