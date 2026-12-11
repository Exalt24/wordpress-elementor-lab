"""Put the QA-101 test plan, a test run and its results into Kiwi TCMS through its JSON-RPC API.

    python scripts/kiwi_report.py setup
    python scripts/kiwi_report.py run --build staging-first --summary "R1 staging, first deploy" --results results/r1-staging-first
    python scripts/kiwi_report.py run --build staging-fixed --summary "R2 staging after the fix" --results results/r2-staging-fixed --close-fixed

`setup` is safe to repeat: it looks each object up by name before it makes one. `run` makes a build and a test run,
one execution per case with the status, the detail line and the evidence files, and a bug for every case that fails
(a case that fails again is added to its open bug instead of a second one). `--close-fixed` closes the bug of a case
that now passes, after a comment saying which build it passed on.

Needs only `requests`. Kiwi runs on a self-signed certificate in this lab, so the certificate check is off.
"""
import argparse
import base64
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings()
LAB = Path(__file__).resolve().parent.parent
URL = "https://localhost:8443/json-rpc/"
USER, PASSWORD = "qa", "qa-lab-only"  # throwaway lab login
PRODUCT, VERSION = "Harbor Lane Recovery sample site", "release-2"
PLAN_NAME = "QA-101 Portuguese Treatment information, disclaimer and language switcher"
STATUS = {"PASSED": 4, "FAILED": 5}

session = requests.Session()
session.verify = False


def rpc(method, *params):
    r = session.post(URL, json={"jsonrpc": "2.0", "method": method, "params": list(params), "id": 1}, timeout=60)
    body = r.json()
    if "error" in body:
        sys.exit(f"{method} failed: {json.dumps(body['error'])[:500]}")
    return body["result"]


def login():
    rpc("Auth.login", USER, PASSWORD)
    return rpc("User.filter", {"username": USER})[0]["id"]


def get_or_create(kind, find, make):
    found = rpc(f"{kind}.filter", find)
    return found[0] if found else rpc(f"{kind}.create", make)


def load_cases():
    return json.loads((LAB / "suite" / "QA-101-cases.json").read_text(encoding="utf-8"))


def setup():
    user = login()
    classification = get_or_create("Classification", {"name": "Web agency sites"}, {"name": "Web agency sites"})
    product = get_or_create("Product", {"name": PRODUCT}, {"name": PRODUCT, "classification": classification["id"]})
    version = get_or_create("Version", {"value": VERSION, "product": product["id"]}, {"value": VERSION, "product": product["id"]})
    category = get_or_create("Category", {"name": "Functional", "product": product["id"]}, {"name": "Functional", "product": product["id"]})
    priorities = {p["value"]: p["id"] for p in rpc("Priority.filter", {})}
    plan = get_or_create("TestPlan", {"name": PLAN_NAME}, {
        "name": PLAN_NAME, "product": product["id"], "product_version": version["id"], "type": 5,
        "text": "Ticket QA-101 (ticket/QA-101.md). Cases TC-01 to TC-12 are written from its acceptance criteria AC1 to AC9.",
    })
    existing = {c["summary"]: c for c in rpc("TestCase.filter", {"plan": plan["id"]})}
    for case in load_cases()["cases"]:
        summary = f"{case['id']} {case['title']}"
        if summary in existing:
            continue
        text = f"**Steps**\n\n{case['steps']}\n\n**Expected result**\n\n{case['expected']}\n"
        made = rpc("TestCase.create", {
            "summary": summary, "product": product["id"], "category": category["id"], "priority": priorities[case["priority"]],
            "case_status": 2, "author": user, "text": text, "requirement": f"QA-101 {case['ac']}",
        })
        rpc("TestPlan.add_case", plan["id"], made["id"])
    print(f"Kiwi ready: product {product['id']}, plan {plan['id']}, {len(rpc('TestCase.filter', {'plan': plan['id']}))} cases")
    return product, version, plan, user


def case_by_tc(plan_id):
    return {c["summary"].split()[0]: c for c in rpc("TestCase.filter", {"plan": plan_id})}


def open_bug_for(tc_id, product_id):
    for b in rpc("Bug.filter", {"product": product_id, "status": True}):
        if b["summary"].startswith(f"[{tc_id}]"):
            return {**b, "id": b.get("id", b.get("pk"))}
    return None


def close_bug(bug_id):
    code = f"from tcms.bugs.models import Bug; Bug.objects.filter(pk={bug_id}).update(status=False)"
    p = subprocess.run(["docker", "exec", "qa_kiwi_web", "/Kiwi/manage.py", "shell", "-c", code], capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        sys.exit("could not close bug " + str(bug_id) + ": " + p.stderr[-400:])


def run(args):
    product, version, plan, user = setup()
    results_dir = LAB / args.results
    results = json.loads((results_dir / "results.json").read_text(encoding="utf-8"))
    build = get_or_create("Build", {"name": args.build, "version": version["id"]}, {"name": args.build, "version": version["id"]})
    test_run = rpc("TestRun.create", {
        "summary": args.summary, "plan": plan["id"], "build": build["id"], "manager": user, "default_tester": user,
        "start_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    })
    cases = case_by_tc(plan["id"])
    base = results["base"]
    dups = dict(pair.split("=") for pair in args.same_root_cause)
    bug_of = {}
    for res in results["cases"]:
        case = cases[res["id"]]
        added = rpc("TestRun.add_case", test_run["id"], case["id"])
        ex = added[0] if isinstance(added, list) else added
        rpc("TestExecution.update", ex["id"], {"status": STATUS[res["status"]], "tested_by": user, "assignee": user})
        rpc("TestExecution.add_comment", ex["id"], f"{res['status']} on {results['env']} ({base}): {res['detail']}")
        for name in res["evidence"]:
            data = (results_dir / name).read_bytes()
            rpc("TestExecution.add_attachment", ex["id"], name, base64.b64encode(data).decode())
        bug = open_bug_for(res["id"], product["id"])
        if res["status"] == "FAILED":
            if bug is None and res["id"] in dups and dups[res["id"]] in bug_of:
                bug = bug_of[dups[res["id"]]]  # the same root cause, already reported under the other case
            if bug is None:
                defn = next(c for c in load_cases()["cases"] if c["id"] == res["id"])
                text = (f"**Environment:** {results['env']}, {base}, build {args.build}\n\n"
                        f"**Steps** (test case {res['id']}, plan {plan['id']})\n\n{defn['steps']}\n\n"
                        f"**Expected**\n\n{defn['expected']}\n\n**Actual**\n\n{res['detail']}\n")
                bug = rpc("Bug.create", {
                    "summary": f"[{res['id']}] {res['title']}: {res['detail'][:90]}", "reporter": user, "assignee": user,
                    "product": product["id"], "version": version["id"], "build": build["id"], "text": text,
                })
            rpc("Bug.add_execution", bug["id"], ex["id"])
            bug_of[res["id"]] = bug
            print(f"{res['id']} FAILED  bug {bug['id']}")
        else:
            if bug is not None:
                rpc("Bug.add_comment", bug["id"], f"Retest passed on build {args.build} ({results['env']}, test run {test_run['id']}).")
                if args.close_fixed:
                    close_bug(bug["id"])
                print(f"{res['id']} PASSED  retest of bug {bug['id']}" + (", closed" if args.close_fixed else ""))
            else:
                print(f"{res['id']} PASSED")
    rpc("TestRun.update", test_run["id"], {"stop_date": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")})
    print(f"test run {test_run['id']}: https://localhost:8443/runs/{test_run['id']}/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    r = sub.add_parser("run")
    r.add_argument("--build", required=True)
    r.add_argument("--summary", required=True)
    r.add_argument("--results", required=True)
    r.add_argument("--close-fixed", action="store_true")
    r.add_argument("--same-root-cause", nargs="*", default=[], metavar="TC-04=TC-03",
                   help="a failing case that shares the root cause of another case is added to that case's bug")
    a = ap.parse_args()
    if a.cmd == "setup":
        setup()
    else:
        run(a)
