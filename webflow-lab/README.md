# Webflow lab

A client for the Webflow Data API v2 that keeps a CMS collection in step with a JSON file and reads form submissions, and a receiver for the `form_submission` webhook that checks the signature and stores each lead once. Python standard library only.

## What is in it

| File | What it does |
|---|---|
| `webflow_client.py` | Lists sites, creates a collection and its fields, creates and updates items by slug, publishes them, reads form submissions page by page and registers the webhook. A second run writes nothing. A 429 waits for `Retry-After`, and a write is never repeated after a 5xx |
| `webhook_receiver.py` | HMAC-SHA256 over `timestamp:body` as sent, a 5 minute window, then one SQLite row per submission id. A duplicate is answered 200 and a failed write 500, so Webflow sends it again |
| `fake_webflow.py` | The stand-in: the API routes the client calls, held in memory, and a form submit that posts a signed webhook |
| `sample_data.json` | Three sample pottery workshops |

## What it ran against

**Against the live API (2026-12-25):** one request. `webflow_client.py sites` with an invalid token reached `api.webflow.com`, and the client reported the refusal as `Webflow 401 not_authorized: Request not authorized`, the same status and code the stand-in uses.

**Against the stand-in:** everything else, including collection and item sync, publishing, form submissions, webhook registration and webhook delivery. It runs on loopback in `fake_webflow.py`, written from Webflow's OpenAPI file and its [webhook guide](https://developers.webflow.com/data/docs/working-with-webhooks) as read on 2026-12-25, with sample data. As an outside check on the signature, a body signed by this code passed `verifySignature()` in Webflow's official JavaScript SDK (`webflow-api` 3.3.4) and a changed body failed it.

- `tests/test_webflow.py`: the client and the receiver over real HTTP, including a register, submit, receive and read back round trip and an HMAC value computed with OpenSSL.
- `tests/test_properties.py`: 30 seeded sync histories with requests that fail before or after taking effect, and 40 seeded runs of genuine, forged, stale and repeated deliveries. It found that a publish which failed after its update had landed was never sent again; the client now publishes any item edited since it was last published.
- `tests/mutation_check.py`: 28 guards broken one at a time, all caught.

## Run it

From the repository root:

```
python webflow-lab/tests/test_webflow.py
python webflow-lab/tests/test_properties.py
python webflow-lab/tests/mutation_check.py
python webflow-lab/fake_webflow.py                 # port 8765, prints the site id and token
```

Then, in another shell with `WEBFLOW_TOKEN=stand-in-token`:

```
python webflow-lab/webflow_client.py --base http://127.0.0.1:8765/v2 sync --site 600000000000000000000001 --data webflow-lab/sample_data.json --publish
```

For a Webflow site, leave out `--base`, put a token with the `cms:write`, `forms:read` and `sites:write` scopes in `WEBFLOW_TOKEN`, register the webhook with `webflow_client.py webhook --secret-file webflow-lab/.webhook_secret`, and give that key to the receiver as `WEBFLOW_WEBHOOK_SECRET` behind an HTTPS address. An OAuth app signs with its client secret instead. Webhooks added in the dashboard carry no signature, so the receiver refuses them.

## To confirm on a live site

The documentation leaves these open, and the code rests on the first reading of each:

- The webhook's `payload.id` stays the same across retries (without an id, the receiver keys on the body).
- Each retry is stamped afresh. Retries are 10 minutes apart and the window is 5.
- Publishing leaves `lastPublished` no earlier than `lastUpdated`.
- The Create Webhook reference asks for an app token, while the webhook guide also describes per-webhook keys for site tokens.
