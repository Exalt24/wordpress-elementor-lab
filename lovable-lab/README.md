---
type: reference
updated: 2026-12-23
---
*A site designed by Lovable, rebuilt as a real Elementor page on the lab WordPress: same layout, fonts, colours, hover and scroll animations, a working contact form, and a phone layout.*

![Lovable's page on the left and the WordPress page on the right, full page at 640 pixels wide each](docs/side_by_side_desktop.png)

## What was done

A Lovable project was generated from one prompt (a one page site for a neighbourhood bakery with a hero, three bake cards, an about section, opening hours and a contact form) on a free Lovable account. Lovable took about three minutes to write it. The page was then read off the rendered preview and rebuilt in WordPress with Elementor Free.

| Step | File |
|---|---|
| Read the rendered page: sections, copy, fonts, hex colours, images, links, and full page screenshots at 1280 and 390 pixels wide with the scroll animations played | `scripts/extract_design.cjs` (an optional `--cdp` address reads a preview that needs a login through a browser that is already signed in) |
| What the read produced, and the four images Lovable generated | `design/assets/`, `docs/lovable_desktop.png`, `docs/lovable_phone.png` |
| Turn that into an Elementor element tree: a full width hero with a background image and dark overlay, boxed sections at 1100 pixels, cards that fade up as they scroll into view, a two column about, hours and contact layout, stacking to one column on a phone | `scripts/build_bakery_tree.py` |
| The pieces Elementor Free has no control for: the card lift and image zoom on hover, the hours table, the form fields and the phone nav spacing | `../wp/mu-plugins/crumb-bakery-style.php` |
| The contact form is Contact Form 7 (a shortcode in the page), because Elementor Free has no form widget | `design/contact-form.txt` |
| Push the tree as a draft, open it in the real Elementor editor, require every one of its 61 elements to read back, then publish and screenshot desktop, phone and a hover frame | `scripts/run_lab.sh` (uses `../scripts/elementor_draft.py push-tree`) and `scripts/shoot_scrolled.cjs` |

`bash lovable-lab/scripts/run_lab.sh` stands up the lab and does all of it. On the last runs it took 55 to 58 seconds, Docker images already pulled.

![The same two pages at phone width](docs/side_by_side_phone.png)

The Elementor page is also live as a static copy at https://crumb-and-co-bakery.pages.dev. `python lovable-lab/scripts/export_static.py` writes it, its form posts to a Cloudflare Pages function (`live/functions/api/message.js`) that stores the message in D1, and `node lovable-lab/scripts/live_check.cjs ./shots` checks it at 1280 and 390 pixels and sends one tagged message.

## What matched and what did not

The page structure, copy, serif and sans fonts (Fraunces and Inter), the colour palette, the three cards, the hours table and the form match when the two are put side by side. The hover frame was measured, not eyeballed: with the pointer on the first card its transform went from none to a 6 pixel lift and its image from none to a 1.1 scale. The scroll animation is Elementor's own fade up, played by scrolling the page before the screenshot.

Differences, all visible in the side by side pictures:

- Lovable's page uses CSS grid and `oklch` colours. The Elementor page uses flex containers and hex colours sampled from the render, so a colour can be a shade off.
- On a phone the Lovable page hides its menu and the WordPress page keeps all four links in one line at a smaller size. The cards sit a little narrower because of the section padding.
- The contact form checks its fields (Contact Form 7). The lab has no mail server, so a message is not delivered anywhere. The Lovable page does not send its messages either.
- The prices, opening hours, address, phone number and email are made up by Lovable and are kept as they were. The bakery is not real.
- Lovable needs a login to open a project preview, so the rebuild runs from the files in this folder and not from a live link to the Lovable project.
- Written from Elementor 4.4 Free and the Hello Elementor theme. A Lovable page with an interactive part (a booking widget, a map, a payment form) needs a plugin chosen for it and is a different job.
