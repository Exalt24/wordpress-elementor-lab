# Base44 calculator

A getaway cost calculator for a sample resort, built with the Base44 AI app builder on its free plan and published at https://cove-stay-calc.base44.app. The page says it is a sample property and creates no booking.

Base44 produced a React front end, a typed `Package` entity (name, nightly rate, included guests, description) holding three rooms, a server function for the data and a pricing library. It took one prompt and one fix prompt.

What I checked on the published page, logged out, in headless Chromium driven by Playwright:

- an independent calculation in Python (Decimal, half up cent rounding) matched all seven fee lines on 12 runs, six cases at a phone width and a desktop width;
- 12 bad inputs (nights 0, 15, 2.5 or empty, guests 0 or 7) each showed an inline error and no total;
- the page never scrolled sideways at 390, 360 or 1440 pixels.

Two things the AI got wrong. The room list came back in no fixed order, so the first preview opened on the middle room; Base44's own check caught it and pinned the cheapest room first. The free plan adds an "Edit with Base44" badge that exists only on the published page, so Base44's check never saw it, and at 390 pixels it covered the Breakdown button of the total bar. I found it by measuring both boxes and moved the bar's button clear of it.

Limits: one page on the free plan with that badge, no code exported to a repository (GitHub sync is a paid feature), and no backend of my own behind it.

## Quote form sent to HighLevel

On 2026-12-15 I added a quote request form to the same app and connected it to a HighLevel developer sandbox. The Inquire button and a new Request this quote button open a form (name, email, optional phone and note) that carries the room, nights, guests and total from the calculator. Base44 built the form and a backend function, `submitQuoteToCrm`, from one prompt; the function reads four Base44 app secrets and makes three HighLevel API v2 calls: upsert the contact (tag `base44-quote`), add a note with the stay details, and open an opportunity in a pipeline stage with the total as its value. The token is a HighLevel private integration with four scopes (contacts and opportunities, read and write), kept only in the Base44 secret; the published page's scripts contain neither it nor the HighLevel host.

I submitted three invented requests on the published page in headless Chromium and read each one back through the HighLevel API: the contact with its tag and source, one note with the room, nights, guests and total, and one opportunity whose value equalled the total the page showed (2,403.52, 853.44 and 860.16). All three passed, and a fourth with the email `not-an-email` was refused on the form and created nothing. The HighLevel side, the scripts, the saved runs and the offline test of the read-back are in [ghl-tenant-bridge](https://github.com/Exalt24/ghl-tenant-bridge/blob/main/docs/base44-quote-intake.md).

![The quote form](base44-quote/run2-2-form.png)

![The request received message](base44-quote/run2-3-confirmation.png)

![The opportunities in HighLevel](base44-quote/highlevel-pipeline.png)

Limits I hit: Base44's free plan shows its code read only ("Code editing is only available on paid plans"), so the function was changed only through prompts and its source is not in this repo; the HighLevel API answers browser preflights, but a call from the page would expose the token, so the function makes the calls; an upsert that matches an older test contact on phone updated that contact instead of making a new one; HighLevel's Inbound Webhook trigger is a premium trigger and was not used or tested here.