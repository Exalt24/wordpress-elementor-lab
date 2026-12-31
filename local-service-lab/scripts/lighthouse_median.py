"""Mobile Lighthouse several times per address, keeping every run and printing the median of each score.
    python local-service-lab/scripts/lighthouse_median.py <out.json> <runs> <url> [<url> ...]
Uses the repository's Lighthouse runner (hubspot-lab/scripts/lighthouse_run.cjs); set CHROME_PATH if the browser is not found."""
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[2] / "hubspot-lab" / "scripts" / "lighthouse_run.cjs"


def main(argv):
    if len(argv) < 3:
        sys.exit("usage: python lighthouse_median.py <out.json> <runs> <url> [<url> ...]")
    out, runs, urls = Path(argv[0]), int(argv[1]), argv[2:]
    saved = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for url in urls:
        results = []
        for i in range(runs):
            part = Path(tempfile.mkdtemp()) / "run.json"
            subprocess.run(["node", str(RUNNER), str(part), "mobile", url], check=True, stdout=subprocess.DEVNULL, timeout=240)
            data = json.loads(part.read_text(encoding="utf-8"))
            results.append(data["runs"][0])
            print(url, "run", i + 1, results[-1]["scores"], flush=True)
        median = {key: statistics.median(r["scores"][key] for r in results) for key in results[0]["scores"]}
        saved[url] = {"lighthouse_version": data["lighthouse_version"], "median": median, "runs": results}
        out.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
        print("MEDIAN", url, median)


if __name__ == "__main__":
    main(sys.argv[1:])
