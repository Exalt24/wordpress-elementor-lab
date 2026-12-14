# Base44 calculator

A getaway cost calculator for a sample resort, built with the Base44 AI app builder on its free plan and published at https://cove-stay-calc.base44.app. The page says it is a sample property and creates no booking.

Base44 produced a React front end, a typed `Package` entity (name, nightly rate, included guests, description) holding three rooms, a server function for the data and a pricing library. It took one prompt and one fix prompt.

What I checked on the published page, logged out, in headless Chromium driven by Playwright:

- an independent calculation in Python (Decimal, half up cent rounding) matched all seven fee lines on 12 runs, six cases at a phone width and a desktop width;
- 12 bad inputs (nights 0, 15, 2.5 or empty, guests 0 or 7) each showed an inline error and no total;
- the page never scrolled sideways at 390, 360 or 1440 pixels.

Two things the AI got wrong. The room list came back in no fixed order, so the first preview opened on the middle room; Base44's own check caught it and pinned the cheapest room first. The free plan adds an "Edit with Base44" badge that exists only on the published page, so Base44's check never saw it, and at 390 pixels it covered the Breakdown button of the total bar. I found it by measuring both boxes and moved the bar's button clear of it.

Limits: one page on the free plan with that badge, no code exported to a repository (GitHub sync is a paid feature), and no backend of my own behind it.