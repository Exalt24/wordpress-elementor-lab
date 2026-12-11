"""Replay the whole QA-101 story from a clean lab: four test runs, the defects they find and the retests that close them.

    python scripts/lab.py up && python scripts/lab.py kiwi-init     (once)
    python scripts/replay_story.py

R1 staging, first deploy      3 cases fail (no language switcher, a double language prefix in two links, no x-default)
   the developer fix goes to staging
R2 staging, fixed             retest of the three, regression of the other nine: all pass, the three bugs close
R3 live, release-2            2 cases fail on one root cause (the Portuguese disclaimer is missing on live)
   the correct Portuguese page goes to live
R4 live, fixed                retest and regression: all pass, the bug closes

Each run writes its evidence into results/ and its executions, bugs and screenshots into Kiwi TCMS.
"""
import subprocess
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent


def step(*args):
    p = subprocess.run([sys.executable, *args], cwd=LAB, timeout=900)
    return p.returncode


def checks(env, port, out):
    p = subprocess.run(["node", "checks/run_checks.cjs", env, f"http://localhost:{port}", out], cwd=LAB, timeout=600)
    return p.returncode


def main():
    step("scripts/kiwi_report.py", "setup")
    step("scripts/lab.py", "deploy", "staging", "first")
    checks("staging", 8101, "results/r1-staging-first")
    step("scripts/kiwi_report.py", "run", "--build", "staging-first", "--summary",
         "R1 staging, first deploy of release-2", "--results", "results/r1-staging-first")

    step("scripts/lab.py", "deploy", "staging", "fixed")
    checks("staging", 8101, "results/r2-staging-fixed")
    step("scripts/kiwi_report.py", "run", "--build", "staging-fixed", "--summary",
         "R2 staging after the developer fix: retest of TC-06, TC-08, TC-09 and regression of the rest",
         "--results", "results/r2-staging-fixed", "--close-fixed")

    step("scripts/lab.py", "deploy", "live")
    checks("live", 8102, "results/r3-live-release-2")
    step("scripts/kiwi_report.py", "run", "--build", "live-release-2", "--summary", "R3 live after the release-2 deploy",
         "--results", "results/r3-live-release-2", "--same-root-cause", "TC-04=TC-03")

    step("scripts/lab.py", "fix-live")
    checks("live", 8102, "results/r4-live-fixed")
    step("scripts/kiwi_report.py", "run", "--build", "live-release-2-fixed", "--summary",
         "R4 live after the Portuguese page was redeployed: retest of TC-03 and TC-04, regression of the rest",
         "--results", "results/r4-live-fixed", "--close-fixed")


if __name__ == "__main__":
    main()
