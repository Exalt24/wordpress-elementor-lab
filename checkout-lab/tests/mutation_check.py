# LIFESPAN: permanent
"""Deliberate breakage check for the checkout check.

    python checkout-lab/tests/mutation_check.py

Copies the lab to a temporary folder, breaks one rule of scripts/checkout_check.py at a time and runs the offline tests. A break counts as caught
only when a test goes red. The unbroken copy must pass first, and each break must match exactly one place in the file.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = "scripts/checkout_check.py"
Q = '"'
MUTANTS = [
    ("the free shipping line becomes exclusive", "free = after >= FREE_FROM", "free = after > FREE_FROM"),
    ("the line is counted before the coupon", "free = after >= FREE_FROM", "free = subtotal >= FREE_FROM"),
    ("the coupon is ignored", "discount = percent_off(subtotal, COUPON_PERCENT) if coupon else 0", "discount = 0"),
    ("rounding is cut instead of half up", "return (amount * pct * 2 + 100) // 200", "return (amount * pct) // 100"),
    ("the flat rate is dropped from the total", "shipping = 0 if free else FLAT", "shipping = 0"),
    ("the offered rates are no longer compared", "if offered != want[" + Q + "rates" + Q + "]:", "if False:"),
    ("the subtotal is no longer compared", "if int(t[" + Q + "total_items" + Q + "]) != want[" + Q + "subtotal" + Q + "]:", "if False:"),
    ("the discount is no longer compared", "if int(t[" + Q + "total_discount" + Q + "]) != want[" + Q + "discount" + Q + "]:", "if False:"),
    ("the shipping charge is no longer compared", "if shipping != expected_shipping:", "if False:"),
    ("the cart total is no longer compared", "if total != want[" + Q + "after_discount" + Q + "] + expected_shipping:", "if False:"),
    ("the order status is no longer compared", "if order.get(" + Q + "status" + Q + ") != wanted_status:", "if False:"),
    ("the payment method is no longer compared", "if order.get(" + Q + "payment_method" + Q + ") != payment:", "if False:"),
    ("the grouped product children are no longer compared", "return got == kids,", "return True,"),
]


def run_tests(folder):
    r = subprocess.run([sys.executable, os.path.join(folder, "tests", "test_checkout_check.py")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode == 0


def main():
    base = tempfile.mkdtemp(prefix="chkmut_")
    try:
        clean = os.path.join(base, "clean")
        shutil.copytree(LAB, clean, ignore=shutil.ignore_patterns("__pycache__", "docs"))
        if not run_tests(clean):
            print("FAIL  the unbroken copy does not pass its own tests")
            return 1
        caught = 0
        for i, (name, old, new) in enumerate(MUTANTS):
            folder = os.path.join(base, "m%d" % i)
            shutil.copytree(clean, folder)
            path = os.path.join(folder, SCRIPT)
            src = open(path, encoding="utf-8", newline="").read()
            if src.count(old) != 1:
                print("FAIL  %s: the text to break matches %d places, not 1" % (name, src.count(old)))
                return 1
            open(path, "w", encoding="utf-8", newline="").write(src.replace(old, new))
            red = not run_tests(folder)
            caught += red
            shutil.rmtree(folder, ignore_errors=True)
            print(("CAUGHT  " if red else "SURVIVED  ") + name)
        print("\n%d of %d breaks caught" % (caught, len(MUTANTS)))
        return 0 if caught == len(MUTANTS) else 1
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
