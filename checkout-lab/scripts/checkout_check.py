# LIFESPAN: permanent
"""Drives a WooCommerce checkout through the Store API and checks every total against a rule table written down here, not read from the shop.

    python checkout-lab/scripts/checkout_check.py http://localhost:8094 [--json]

The shop under test has a flat rate shipping of 150 pesos, free shipping from 1500 pesos (counted after a coupon), a coupon WELCOME10 (10 percent
off) and cash on delivery and bank transfer payments. Each scenario builds a cart, applies the coupon or not, reads the cart totals and the shipping
rates the shop offers, picks one, places the order and compares the numbers with `expected_cart`. A scenario passes only when the offered
rates, the cart total and the placed order all agree with the table.

Standard library only. `http` is the network function and is replaced in the tests.
"""
import json
import sys
import urllib.error
import urllib.request

FLAT = 15000          # centavos
FREE_FROM = 150000    # centavos, counted after the coupon
COUPON_PERCENT = 10


def percent_off(amount, pct):
    """Whole centavos, half up, so 10 percent of 38000 is 3800 and of 45050 is 4505."""
    return (amount * pct * 2 + 100) // 200


def expected_cart(lines, coupon):
    """lines: list of (unit price in centavos, quantity). Returns the totals the shop must show for the cheapest offered rate."""
    subtotal = sum(price * qty for price, qty in lines)
    discount = percent_off(subtotal, COUPON_PERCENT) if coupon else 0
    after = subtotal - discount
    free = after >= FREE_FROM
    rates = ["free_shipping"] if free else []
    rates.append("flat_rate")
    shipping = 0 if free else FLAT
    return {"subtotal": subtotal, "discount": discount, "after_discount": after, "rates": sorted(rates), "shipping": shipping, "total": after + shipping}


def http(method, url, body=None, headers=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "null"), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8") or "null")
        except ValueError:
            payload = None
        return e.code, payload, dict(e.headers)


class Cart:
    def __init__(self, base):
        self.base = base.rstrip("/") + "/wp-json/wc/store/v1"
        self.token = None
        self.nonce = None

    def call(self, method, path, body=None):
        h = {}
        if self.token:
            h["Cart-Token"] = self.token
        if self.nonce:
            h["Nonce"] = self.nonce
        status, data, headers = http(method, self.base + path, body, h)
        low = {k.lower(): v for k, v in headers.items()}
        self.token = low.get("cart-token", self.token)
        self.nonce = low.get("nonce", self.nonce)
        return status, data


def find_products(base):
    status, data, _ = http("GET", base.rstrip("/") + "/wp-json/wc/store/v1/products?per_page=50")
    out = {}
    for p in data or []:
        out[p["name"]] = p
    return out


def scenario(base, name, picks, coupon, rate_id_wanted, payment):
    """picks: list of (product name, variation attribute value or None, quantity). Returns (ok, detail)."""
    products = find_products(base)
    cart = Cart(base)
    cart.call("GET", "/cart")
    lines = []
    for pname, option, qty in picks:
        p = products[pname]
        body = {"id": p["id"], "quantity": qty}
        price = int(p["prices"]["price"])
        if option:
            v = next(v for v in p["variations"] if any(a["value"] == option for a in v["attributes"]))
            body = {"id": v["id"], "quantity": qty}
            st, vp = http("GET", base.rstrip("/") + "/wp-json/wc/store/v1/products/%d" % v["id"])[:2]
            price = int(vp["prices"]["price"]) if st == 200 and vp else price
        st, data = cart.call("POST", "/cart/add-item", body)
        if st >= 300:
            return False, "%s: add-item answered %s %s" % (name, st, (data or {}).get("message"))
        lines.append((price, qty))
    if coupon:
        st, data = cart.call("POST", "/cart/apply-coupon", {"code": coupon})
        if st >= 300:
            return False, "%s: coupon refused %s %s" % (name, st, (data or {}).get("message"))
    st, data = cart.call("GET", "/cart")
    want = expected_cart(lines, coupon)
    offered = sorted(r["rate_id"].split(":")[0] for pk in data["shipping_rates"] for r in pk["shipping_rates"])
    # a destination is needed before the shop offers rates
    if not offered:
        addr = address()
        cart.call("PUT", "/cart/update-customer", {"billing_address": addr, "shipping_address": addr})
        st, data = cart.call("GET", "/cart")
        offered = sorted(r["rate_id"].split(":")[0] for pk in data["shipping_rates"] for r in pk["shipping_rates"])
    problems = []
    if offered != want["rates"]:
        problems.append("rates offered %s, expected %s" % (offered, want["rates"]))
    rate = next((r for pk in data["shipping_rates"] for r in pk["shipping_rates"] if r["rate_id"].startswith(rate_id_wanted)), None)
    if rate is None:
        return False, "%s: %s; rate %s is not offered" % (name, "; ".join(problems), rate_id_wanted)
    cart.call("POST", "/cart/select-shipping-rate", {"package_id": 0, "rate_id": rate["rate_id"]})
    st, data = cart.call("GET", "/cart")
    t = data["totals"]
    shipping = int(t["total_shipping"])
    total = int(t["total_price"])
    if int(t["total_items"]) != want["subtotal"]:
        problems.append("subtotal %s, expected %s" % (t["total_items"], want["subtotal"]))
    if int(t["total_discount"]) != want["discount"]:
        problems.append("discount %s, expected %s" % (t["total_discount"], want["discount"]))
    expected_shipping = 0 if rate_id_wanted == "free_shipping" else FLAT
    if shipping != expected_shipping:
        problems.append("shipping %s, expected %s" % (shipping, expected_shipping))
    if total != want["after_discount"] + expected_shipping:
        problems.append("cart total %s, expected %s" % (total, want["after_discount"] + expected_shipping))
    addr = address()
    st, order = cart.call("POST", "/checkout", {"billing_address": addr, "shipping_address": addr, "payment_method": payment})
    if st >= 300:
        return False, "%s: checkout answered %s %s" % (name, st, (order or {}).get("message"))
    if order.get("payment_method") != payment:
        problems.append("order paid by %s, expected %s" % (order.get("payment_method"), payment))
    wanted_status = {"cod": "processing", "bacs": "on-hold"}[payment]
    if order.get("status") != wanted_status:
        problems.append("order status %s, expected %s" % (order.get("status"), wanted_status))
    if problems:
        return False, "%s: %s" % (name, "; ".join(problems))
    return True, "%s: order %s, total %d.%02d, %s, %s" % (name, order.get("order_id"), total // 100, total % 100, rate["rate_id"].split(":")[0], payment)


def address():
    return {"first_name": "Test", "last_name": "Buyer", "address_1": "1 Test Street", "city": "Cebu City", "state": "CEB", "postcode": "6000", "country": "PH", "email": "buyer@example.com", "phone": "09170000000"}


SCENARIOS = [
    ("one coffee, flat rate, cash on delivery", [("Barako coffee 250 g", None, 1)], None, "flat_rate", "cod"),
    ("one coffee with the coupon, bank transfer", [("Barako coffee 250 g", None, 1)], "WELCOME10", "flat_rate", "bacs"),
    ("a large variation of the variable product", [("Tea sampler", "Large", 1)], None, "flat_rate", "cod"),
    ("two large variations reach free shipping", [("Tea sampler", "Large", 2)], None, "free_shipping", "cod"),
    ("free shipping with the coupon still above the line", [("Barako coffee 250 g", None, 4)], "WELCOME10", "free_shipping", "bacs"),
    ("the coupon pulls the cart under the free shipping line", [("Calamansi honey", None, 4)], "WELCOME10", "flat_rate", "cod"),
    ("the same cart without the coupon is free to ship", [("Calamansi honey", None, 4)], None, "free_shipping", "cod"),
]


def grouped_children(base):
    products = find_products(base)
    g = products.get("Merienda gift box")
    if not g:
        return False, "the grouped product is missing"
    kids = sorted(products[n]["id"] for n in ("Barako coffee 250 g", "Calamansi honey"))
    got = sorted(g.get("grouped_products") or [])
    return got == kids, "grouped product lists %s, expected %s" % (got, kids)


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    base = argv[0]
    results = []
    for name, picks, coupon, rate, payment in SCENARIOS:
        results.append(scenario(base, name, picks, coupon, rate, payment))
    results.append(grouped_children(base))
    if "--json" in argv:
        print(json.dumps([{"ok": ok, "detail": d} for ok, d in results], indent=1))
    else:
        for ok, d in results:
            print(("PASS  " if ok else "FAIL  ") + d)
        print("%d of %d checks pass" % (sum(1 for ok, _ in results if ok), len(results)))
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
