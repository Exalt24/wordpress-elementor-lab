# Wix lab

A three page sample site built and published in the Wix editor on the free plan: a home page with a campaign sign up form, an outlets page with a call button per outlet, and a pricing page with three plans. It is a sample site with sample data for Refill Corner, a neighbourhood refill shop with three outlets.

Public address: https://danielalexiscruzpr.wixsite.com/refill-corner

Host and plan: Wix, free plan, free `wixsite.com` subdomain. Nothing was bought and no card was entered. The Upgrade and Connect Your Domain offers were left alone. Published on 2026-12-10 and republished on 2026-12-30 with a plans page.

On 2026-12-30 the same site got [delivery after an order](#delivery-after-an-order) (email plus a Google Sheet), a welcome email automation for the sign up form and a [Telegram flow in ManyChat](#telegram-flow-in-manychat). An [email campaign](#email-campaign) was built and sent the same day.

![The live home page at 1280 wide](docs/01-home-desktop-1280.png)

## How it was made

1. Signed in to Wix with Continue with Google, so there was no password to set and no human check to pass. Created the site and named it Refill Corner.
2. Built the three pages in the classic Wix editor, section by section: a hero heading, a three column text row and a Wix Forms contact form on Home; one library section per outlet on Outlets; three plan cards on Pricing. Page text was typed in the editor itself.
3. On Outlets every outlet is its own block with an address, opening hours and a button. Each button is a Wix button whose link is set to Phone number, so the published button is a `tel:` link (`tel:+63325550101`, `tel:+63325550102`, `tel:+63325550103`).
4. On Home the form is a Wix Forms form named Free refill signup (first name, last name, email, message, Submit). Its title was changed to Get your sample free refill, and its confirmation message is Wix's default, Thanks for submitting!
5. Set a page title, a description and a short address for each page in its SEO settings, then checked the phone layout in the editor's mobile view (picture 07), saved and pressed Publish.
6. Checked the published site, not the editor: loaded each page at 1280 and 390 wide, read the pages, ran the repo's own SEO audit on them and submitted the form once.

## What was built, page by page

| Page | Address | What is on it | Title tag | Description |
|---|---|---|---|---|
| Home | `/refill-corner` | Refill Corner heading, a Bring Your Own Jar section with three short columns, the campaign sign up form, a footer line that says it is a sample | Refill Corner \| Sample refill shop site, 3 outlets (50 characters) | 142 characters |
| Outlets | `/outlets` | Lahug, Banilad and Mandaue outlets, each with address, phone number, opening hours and a Call button | Outlets \| Refill Corner sample site (35) | 156 characters |
| Pricing | `/pricing` | Starter (PHP 99 per visit), Household (PHP 349 per month), Family (PHP 599 per month), each with three lines of what it includes | Plans and Pricing \| Refill Corner sample site (45) | 152 characters |

The three SEO titles and descriptions were read back from the published pages' own `<title>` and `<meta name="description">`, so they are what a search engine sees and not just what the settings panel held.

The text is short sample text. Prices, addresses, phone numbers (the `+63 32 555 01xx` range) and opening hours are sample data, and the page footer marks it as a sample site.

## What was checked

| Check | Result |
|---|---|
| Live URL loads at 1280 wide, three pages | Loaded, read ([01](docs/01-home-desktop-1280.png), [02](docs/02-outlets-desktop-1280.png), [03](docs/03-pricing-desktop-1280.png)) |
| Live URL loads at 390 wide with a phone user agent | Loaded, read ([04](docs/04-home-phone-390.png), [05](docs/05-outlets-phone-390.png), [06](docs/06-pricing-phone-390.png)). Wix swaps in its mobile layout: the menu becomes a burger icon and the columns stack |
| Wix mobile editor view | Looked at the home page in it ([07](docs/07-wix-mobile-editor-home.png)). Columns stack, the form is one column |
| Call buttons | Three `tel:` links found in the published Outlets HTML, one per outlet |
| Page titles and descriptions | Present on all three pages and the right length (table above) |
| `scripts/seo_audit.py` from this repo, on the live pages | Home 12 of 15, Outlets 13 of 15, Pricing 13 of 15. Output: [docs/seo_audit_live.txt](docs/seo_audit_live.txt) |
| Form submitted once with sample data | Test Shopper, test.shopper@example.com. The live page showed "Thanks for submitting!" ([08](docs/08-form-confirmation-live.png)) and the Wix dashboard, Forms and Submissions, listed one submission from the Free refill signup form, status New ([09](docs/09-dashboard-submission.png)) |

What the audit did not pass, and why it was left: no JSON-LD on any page (none was added), a heading jump on Home (an h5 follows the h2, h1 > h2 > h5) and HTML over 200 KB (Wix's own scripts, 348 to 728 KB). I counted these as findings and did not hand edit around them.

A first and second form submission, done by filling the fields with Playwright's instant `fill`, cleared the form on screen but never reached the dashboard. The third, which typed the fields key by key and moved the mouse onto the button, did. So a script that fills the form instantly was not a fair test of the form, and only the typed one is counted as the submission above.

## Delivery after an order

Added on 2026-12-30: the Wix Pricing Plans app, one plan (Sample 4 Week Workout Program, PHP 0) on the [plans page](https://danielalexiscruzpr.wixsite.com/refill-corner/pricing-plans), and a Wix Automation named Deliver the sample program after an order.

1. Trigger: Wix Pricing Plans, Plan ordered.
2. Send an email to the buyer with a link to the [program PDF](sample/sample-4-week-program.pdf) and a warm up video on YouTube.
3. Update Google Sheets: one row per order with order ID, first name, last name, email, program, price and plan start. This is the Google Sheets action built into Wix Automations, not Zapier.

A second tab in the sheet, Clients, lists each client once with an order count, using a `QUERY` formula over the order rows.

| Check | Result |
|---|---|
| Two orders for one test client, recorded from the dashboard (Sell a Pricing Plan, marked as paid, PHP 0) | Two delivery emails arrived in the test inbox, at 09:10 and 09:13 ([11](docs/11-delivery-email.png)) |
| The sheet after both orders | Two order rows with different order IDs, one client row with Orders = 2 ([13](docs/13-orders-sheet.png), email column covered) |
| Automation run log for the first order | Trigger, email and sheet steps all marked done in 4 seconds ([12](docs/12-automation-run.png)) |
| The PDF and video links in the email | Both load |
| Buy Now as a visitor | The checkout says "We can't accept online payments" on the free plan, so the orders were recorded from the dashboard |
| Header after the app added its cart and Log In items | They overlapped the menu on desktop and the site name on phones. Both were moved and the site republished ([10](docs/10-pricing-plans-live.png), [16](docs/16-pricing-plans-phone-390.png)) |

The Sheets action appends a row every time the automation runs and has no lookup by order ID, so one row per order rests on Wix running the automation once per order.

## Sign up welcome email

A second automation, Welcome the sample refill sign up: trigger Wix Forms, Form submitted, for the Free refill signup form; action Send an email. Both automations show as active ([15](docs/15-automations-list.png)). The welcome one runs on a submission from the live form; the automation editor has no test run button.

## Telegram flow in ManyChat

A ManyChat free account with one Telegram channel (a test bot) and one live flow ([14](docs/14-manychat-flow.png)): a welcome message with a Get the program button, which leads to a second message with the PDF and video links. The flow is set live.

## Email campaign

One campaign built in Wix Email Marketing on the free plan, sent on 2026-12-30 to the lab's own test inbox.

| Part | What it is |
|---|---|
| Subject and preview text | "Your 4 week sample program", "Warm up video and printable PDF" |
| Body | A heading, one line of text and a See the program button that opens the plans page |
| Recipients | A contact label, Test inbox, holding one contact, so the estimated recipient count was 1 |
| Sender | Refill Corner sample site, on Wix's default `wixsitemail.com` address |

![The campaign overview with subject, sender and one recipient](docs/17-campaign-overview.png)

It arrived in the Gmail inbox. Gmail hid its images behind a warning until Show images was pressed.

![The campaign email as it arrived in Gmail](docs/18-campaign-inbox.png)

The campaign's statistics page showed sent to 1 contact, delivered 1, opened 1, clicked 1, bounced 0 and no spam complaints. The open and the click are my own test, from opening the message and pressing its button.

![The campaign statistics page](docs/19-campaign-statistics.png)

## Free plan limits

- With Pricing Plans a plan can be created and ordered from the dashboard, but the online checkout cannot take an order.
- Automation emails count against the free Email Marketing quota of 200 a month. The Email Marketing page showed 3 of 200 sent after the campaign.

- A Wix banner, "This website was built on Wix. Create yours today.", sits across the top of every page and cannot be removed on the free plan.
- The address is a `wixsite.com` subdomain. A custom domain needs a paid plan, which this lab does not buy. The editor offers refill-corner.com as available, and that offer was ignored.
- The dashboard shows "3/4 forms created, you've almost reached the form limit on your plan". Wix Forms created three forms (this one and two it adds by itself) out of four allowed.
- Several upgrade pop ups and an AI chat panel appear in the dashboard. None was needed.

## Limits of this lab

- It is a sample site with sample data on the free plan.
- No images were used. An attempt to change the placeholder images in the editor never opened the media manager, so the pages are text and section layout only.
- The mobile layout is Wix's automatic one with no per page tuning. On the phone the Outlets and Pricing pages have tall empty gaps ([05](docs/05-outlets-phone-390.png), [06](docs/06-pricing-phone-390.png)), left in the published site as found.
- The outlet blocks use a library section whose icons do not match their labels (an envelope above "Hours", a thumbs up above "Call us").
- The Pricing page is three plan cards, not a comparison table with a row per feature.
- The sign up form feeds the Wix dashboard and the welcome email automation.
- No Velo code, no Wix Stores, no Bookings and no blog. The one added app is Wix Pricing Plans, which brings member and checkout pages with it.
- Pictures 01 to 09 were taken on 2026-12-10, before the header gained the cart, Log In and My Subscriptions items.
- One browser session did the building. The editor tab was closed twice by a timer on this machine while editing and was reopened from its saved state each time. Wix keeps its own autosave, so nothing was lost.
