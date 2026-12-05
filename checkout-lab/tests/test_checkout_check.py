# LIFESPAN: permanent
"""Offline tests for the checkout lab's rule table and for the scenario runner against a fake shop.
The fake shop is a small class that answers the Store API calls from a rule it is given, so a shop that breaks one rule must fail exactly that scenario.
    python checkout-lab/tests/test_checkout_check.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import checkout_check as cc  # noqa: E402

FAILS = []


def check(name, got, want):
    ok = got == want
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   got %r, want %r" % (got, want)))
    if not ok:
        FAILS.append(name)


# 1. the rule table
check("10 percent of 380 pesos", cc.percent_off(38000, 10), 3800)
check("half up on an odd centavo", cc.percent_off(45050, 10), 4505)
check("half up on a half centavo", cc.percent_off(45005, 10), 4501)
check("no coupon, one coffee", cc.expected_cart([(42000, 1)], False), {"subtotal": 42000, "discount": 0, "after_discount": 42000, "rates": ["flat_rate"], "shipping": 15000, "total": 57000})
check("coupon on one coffee", cc.expected_cart([(42000, 1)], True)["total"], 37800 + 15000)
check("exactly on the free shipping line", cc.expected_cart([(150000, 1)], False)["rates"], ["flat_rate", "free_shipping"])
check("a centavo under the line", cc.expected_cart([(149999, 1)], False)["rates"], ["flat_rate"])
check("coupon pulls 1520 pesos under the line", cc.expected_cart([(38000, 4)], True)["rates"], ["flat_rate"])
check("the same cart without the coupon", cc.expected_cart([(38000, 4)], False)["shipping"], 0)
check("coupon, still free", cc.expected_cart([(42000, 4)], True)["total"], 151200)
check("two lines add up", cc.expected_cart([(50000, 1), (90000, 1)], False)["subtotal"], 140000)


# 2. the runner against a fake shop
class FakeShop:
    """A shop that follows the rule table, with switches that break one rule."""

    def __init__(self, free_from=cc.FREE_FROM, flat=cc.FLAT, discount_pct=cc.COUPON_PERCENT, status=None, always_free=False, extra=None, echo_payment=None):
        self.free_from, self.flat, self.discount_pct, self.status = free_from, flat, discount_pct, status
        self.always_free, self.extra, self.echo_payment = always_free, extra or {}, echo_payment
        self.lines, self.coupon, self.rate = [], False, None
        self.catalog = {
            "Barako coffee 250 g": {"id": 1, "name": "Barako coffee 250 g", "prices": {"price": "42000"}, "variations": [], "grouped_products": []},
            "Calamansi honey": {"id": 2, "name": "Calamansi honey", "prices": {"price": "38000"}, "variations": [], "grouped_products": []},
            "Tea sampler": {"id": 3, "name": "Tea sampler", "prices": {"price": "50000"}, "variations": [
                {"id": 31, "attributes": [{"name": "Size", "value": "Small"}]}, {"id": 32, "attributes": [{"name": "Size", "value": "Large"}]}], "grouped_products": []},
            "Merienda gift box": {"id": 4, "name": "Merienda gift box", "prices": {"price": "0"}, "variations": [], "grouped_products": [1, 2]},
        }
        self.variation_price = {31: "50000", 32: "90000"}

    def totals(self):
        sub = sum(p * q for p, q in self.lines)
        disc = (sub * self.discount_pct * 2 + 100) // 200 if self.coupon else 0
        return sub, disc

    def http(self, method, url, body=None, headers=None, timeout=30):
        path = url.split("/wc/store/v1", 1)[1]
        h = {"Cart-Token": "t"}
        if path.startswith("/products?"):
            return 200, list(self.catalog.values()), h
        if path.startswith("/products/"):
            vid = int(path.rsplit("/", 1)[1])
            return 200, {"prices": {"price": self.variation_price[vid]}}, h
        if path == "/cart/add-item":
            price = int(self.variation_price.get(body["id"]) or {1: "42000", 2: "38000"}[body["id"]])
            self.lines.append((price, body["quantity"]))
            return 200, {}, h
        if path == "/cart/apply-coupon":
            self.coupon = True
            return 200, {}, h
        if path == "/cart/update-customer":
            return 200, {}, h
        if path == "/cart/select-shipping-rate":
            self.rate = body["rate_id"]
            return 200, {}, h
        if path == "/cart":
            sub, disc = self.totals()
            rates = [{"rate_id": "flat_rate:1"}]
            if self.always_free or sub - disc >= self.free_from:
                rates.append({"rate_id": "free_shipping:2"})
            ship = self.flat if (self.rate or "").startswith("flat") else 0
            return 200, {"shipping_rates": [{"shipping_rates": rates}], "totals": {"total_items": str(sub + self.extra.get("items", 0)), "total_discount": str(disc + self.extra.get("discount", 0)), "total_shipping": str(ship + self.extra.get("shipping", 0)), "total_price": str(sub - disc + ship + self.extra.get("total", 0))}}, h
        if path == "/checkout":
            return 200, {"order_id": 99, "status": self.status or {"cod": "processing", "bacs": "on-hold"}[body["payment_method"]], "payment_method": self.echo_payment or body["payment_method"]}, h
        return 404, None, h


def run_all(shop):
    cc.http = shop.http
    out = []
    for name, picks, coupon, rate, payment in cc.SCENARIOS:
        shop.lines, shop.coupon, shop.rate = [], False, None
        out.append(cc.scenario("http://t", name, picks, coupon, rate, payment))
    return out


def failing(shop):
    return [d.split(":")[0] for ok, d in run_all(shop) if not ok]


check("a shop that follows the table passes every scenario", failing(FakeShop()), [])
check("a free shipping line of 1520 fails the scenario that lands on 1512", failing(FakeShop(free_from=152000)), ["free shipping with the coupon still above the line"])
check("a 12 percent coupon fails the scenarios that use it", sorted(failing(FakeShop(discount_pct=12))), sorted(["one coffee with the coupon, bank transfer", "free shipping with the coupon still above the line", "the coupon pulls the cart under the free shipping line"]))
check("a flat rate of 200 fails the flat rate scenarios", sorted(failing(FakeShop(flat=20000))), sorted(["one coffee, flat rate, cash on delivery", "one coffee with the coupon, bank transfer", "a large variation of the variable product", "the coupon pulls the cart under the free shipping line"]))
check("orders left pending fail every scenario", len(failing(FakeShop(status="pending"))), len(cc.SCENARIOS))
check("offering free shipping under the line fails only the scenarios that expect a flat rate only", failing(FakeShop(always_free=True)), ["one coffee, flat rate, cash on delivery", "one coffee with the coupon, bank transfer", "a large variation of the variable product", "the coupon pulls the cart under the free shipping line"])
every = [name for name, *_ in cc.SCENARIOS]
check("a wrong subtotal on the cart fails every scenario", failing(FakeShop(extra={"items": 100})), every)
check("a wrong discount on the cart fails every scenario", failing(FakeShop(extra={"discount": 100})), every)
check("a wrong shipping charge on the cart fails every scenario", failing(FakeShop(extra={"shipping": 100})), every)
check("a wrong cart total fails every scenario", failing(FakeShop(extra={"total": 100})), every)
check("an order paid by the wrong gateway fails the bank transfer scenarios", failing(FakeShop(echo_payment="cod")), ["one coffee with the coupon, bank transfer", "free shipping with the coupon still above the line"])
shop = FakeShop()
cc.http = shop.http
check("grouped product with the right children", cc.grouped_children("http://t")[0], True)
shop.catalog["Merienda gift box"]["grouped_products"] = [1]
check("grouped product missing a child", cc.grouped_children("http://t")[0], False)

print("%d failed" % len(FAILS) if FAILS else "all pass")
sys.exit(1 if FAILS else 0)
