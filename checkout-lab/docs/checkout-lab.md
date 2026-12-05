# Checkout lab

A local WooCommerce shop set up the way a store owner sets one up in the admin (categories, simple, variable and grouped products, shipping, a coupon, two payment methods), and a script that places real orders through WooCommerce's Store API and checks every total against a rule table written down in the script. Everything runs in Docker on one machine with WooCommerce 11.3 on WordPress 7; the products and the buyer are invented.

## What is configured

| Part | Setting |
|---|---|
| Catalogue | two categories ("Tea and coffee", "Gift boxes"); two simple products; a variable product ("Tea sampler") with a Small and a Large variation at different prices; a grouped product ("Merienda gift box") that holds the two simple products |
| Shipping | one zone, the Philippines: a flat rate of 150 pesos, and free shipping that switches on at 1500 pesos |
| Discount | a coupon `WELCOME10`, 10 percent off |
| Payments | cash on delivery and bank transfer on, both for guest checkout |
| Currency | Philippine peso, no tax |

`scripts/setup.sh` builds all of it from nothing with WP-CLI and WooCommerce's own `wp wc` commands.

## What the check does

`scripts/checkout_check.py` runs seven carts. Each one is built through the Store API with a cart token, optionally takes the coupon, and the script then reads the shipping rates the shop offers, picks one, reads the cart totals and places the order. A cart passes only when the offered rates, the subtotal, the discount, the shipping charge, the cart total, the order's payment method and its status (processing for cash on delivery, on hold for bank transfer) all match `expected_cart`, which is arithmetic in the script and not a value read back from the shop. An eighth check reads the grouped product and confirms it lists its two children.

The carts are chosen around the free shipping line, which WooCommerce counts after the coupon: four jars of honey are 1520 pesos and ship free, and the same cart with the coupon is 1368 pesos and pays the 150 flat rate (1518 in all); four bags of coffee with the coupon are 1512 pesos and still ship free.

## Results (own runs, 2026-12-06)

| Run | Result |
|---|---|
| The shop as configured (`docs/checkout_run_correct.txt`) | 8 of 8, seven orders placed |
| Free shipping threshold set to 1520 instead of 1500, as a planted defect (`docs/checkout_run_planted_defect.txt`) | 7 of 8: the cart that lands on 1512 is no longer offered free shipping, and the script names the rates it saw |
| Threshold set back to 1500 | 8 of 8 |

`tests/test_checkout_check.py` runs the rule table and the runner against a fake shop that follows the table, with switches that break one rule at a time (a wrong free shipping line, a different coupon percentage, a different flat rate, orders left pending, a wrong figure on the cart, an order paid by the wrong method). `tests/mutation_check.py` breaks 13 rules in the script one at a time and every break turns a test red.

## Run it

```bash
bash checkout-lab/scripts/setup.sh
python checkout-lab/scripts/checkout_check.py http://localhost:8094
python checkout-lab/tests/test_checkout_check.py
python checkout-lab/tests/mutation_check.py
```

## Limits

Payment is cash on delivery and bank transfer, which WooCommerce ships with: no card gateway, no Stripe or PayPal plugin and no live payment was tried. The shipping is one zone, one flat rate and one free shipping rule; no carrier rates, no weights, no tax. The grouped product is WooCommerce's own, not a paid bundles plugin, so a bundle that sets its own price is not built here. Orders were placed through the Store API, not through the checkout page in a browser. Conversion, revenue and rankings are not measured.
