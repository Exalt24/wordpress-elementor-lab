#!/usr/bin/env python3
# LIFESPAN: permanent
"""Breaks the redesign checker one decision at a time and needs a test to turn red each time.

The breaks come from the checker's own syntax tree, never from hand written text pairs: every `if` test inside the checking functions is
replaced by False (the rule never fires) and every loop in the address comparison is emptied. A reworded checker therefore still gets mutated.

    python recipe-lab/tests/mutation_check.py
"""
import ast
import pathlib
import subprocess
import sys

LAB = pathlib.Path(__file__).resolve().parent.parent
CHECK = LAB / "scripts" / "redesign_check.py"
# the functions that hold a rule; the network and printing code is exercised by the live run, not by these offline tests
RULE_FUNCTIONS = {"handle_starttag", "handle_endtag", "home_problems", "post_problems", "speed_problems", "url_problems", "feature_problems",
                  "restore_problems", "sample_of"}
# a break that cannot change behaviour, with the reason; anything else that survives fails the run
EQUIVALENT = {}


class Mutator(ast.NodeTransformer):
    def __init__(self, target):
        self.target = target
        self.seen = -1
        self.func = None
        self.done = None

    def visit_FunctionDef(self, node):
        before, self.func = self.func, node.name
        self.generic_visit(node)
        self.func = before
        return node

    def _hit(self, node):
        if self.func not in RULE_FUNCTIONS:
            return False
        self.seen += 1
        return self.seen == self.target

    def visit_If(self, node):
        self.generic_visit(node)
        if self._hit(node):
            self.done = "%s, line %d: the test `%s` is always false" % (self.func, node.lineno, ast.unparse(node.test))
            node.test = ast.Constant(False)
        return node

    def visit_For(self, node):
        self.generic_visit(node)
        if self.func == "url_problems" and self._hit(node):
            self.done = "%s, line %d: the loop over `%s` runs zero times" % (self.func, node.lineno, ast.unparse(node.iter))
            node.iter = ast.List(elts=[], ctx=ast.Load())
        return node


def mutants(tree_source):
    n = 0
    while True:
        tree = ast.parse(tree_source)
        m = Mutator(n)
        out = ast.unparse(ast.fix_missing_locations(m.visit(tree)))
        if m.done is None:
            return
        yield m.done, out
        n += 1


def run_tests():
    r = subprocess.run([sys.executable, str(LAB / "tests" / "test_redesign_check.py")], capture_output=True, text=True, encoding="utf-8", timeout=120)
    return r.returncode == 0


def main():
    if not run_tests():
        print("the tests fail before any break: fix that first")
        return 2
    original = CHECK.read_text(encoding="utf-8")
    survived = []
    total = 0
    for what, broken in mutants(original):
        total += 1
        CHECK.write_text(broken, encoding="utf-8")
        try:
            caught = not run_tests()
        finally:
            CHECK.write_text(original, encoding="utf-8")
        if caught:
            print("caught   " + what)
        elif what in EQUIVALENT:
            print("EQUIVALENT " + what + " (" + EQUIVALENT[what] + ")")
        else:
            print("SURVIVED " + what)
            survived.append(what)
    print("%d of %d breaks caught%s" % (total - len(survived), total, "" if not survived else ", %d survived" % len(survived)))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
