# Breakdance lab

A page built in the Breakdance builder itself, on a local WordPress in Docker with the free plugin (3.0.4 on 2026-12-23).

![The page in the Breakdance builder](docs/builder.png)

`scripts/build_page.cjs` opens the builder in a headless browser and works it as a person would: Add, pick Section, Heading, Text or Button, type in the element panel, choose the h1 tag, set the button link, Save. The content is in `page.json`. `scripts/check_page.py` reads the published page and compares its sections, elements, heading levels, text and button link with that file.

| Desktop, 1280 pixels | Phone, 390 pixels |
|---|---|
| ![Published page on desktop](docs/published.png) | ![Published page on a phone](docs/published-phone.png) |

## Run it

From the repository root, with Docker, `bash`, `curl`, Python 3 and Node with Playwright. Stop the other lab first, since both use port 8087. Set `PLAYWRIGHT_PATH` if Playwright is installed globally.

```
bash breakdance-lab/scripts/setup.sh
node breakdance-lab/scripts/build_page.cjs
python breakdance-lab/scripts/check_page.py http://localhost:8087/care-plans/
python breakdance-lab/tests/test_check_page.py
docker compose -p breakdance-lab down -v
```

`build_page.cjs` also writes `docs/builder.png`. The test runs offline on `docs/published.html`, the page as the server sent it.

It uses the free elements only, with Breakdance's default styling.