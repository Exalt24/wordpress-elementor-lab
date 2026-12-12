// LIFESPAN: permanent
// Offline tests for the proxy rules, with a fake fetch standing in for the two origins. Run: node --test proxy-lab/worker/test/
import test from "node:test";
import assert from "node:assert/strict";
import { pickOrigin, forwardHeaders, rewriteLocation, handle } from "../src/route.js";

const env = { WP_ORIGIN: "http://wp.internal:8090/", SITE_ORIGIN: "http://site.internal:8091", REWRITE_LOCATION: "on" };

function fakeFetch(reply) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init });
    return reply(url, init);
  };
  fn.calls = calls;
  return fn;
}

test("blog paths go to WordPress and nothing else does", () => {
  for (const p of ["/blog", "/blog/", "/blog/post/", "/blog/wp-content/a.css", "/blog/?p=1"]) {
    assert.equal(pickOrigin(p.split("?")[0]), "wp", p);
  }
  for (const p of ["/", "/about", "/blogger", "/blog-archive", "/blogs/", "/Blog/", "/x/blog/"]) {
    assert.equal(pickOrigin(p), "site", p);
  }
});

test("the origin sees the public scheme and host and no Host header of the client", () => {
  const h = forwardHeaders({ host: "localhost:8787", accept: "text/html" }, new URL("https://example.com/blog/"), "203.0.113.9");
  assert.equal(h.get("x-forwarded-proto"), "https");
  assert.equal(h.get("x-forwarded-host"), "example.com");
  assert.equal(h.get("x-forwarded-for"), "203.0.113.9");
  assert.equal(h.get("host"), null);
  assert.equal(h.get("accept"), "text/html");
});

test("a plain http public address is forwarded as http", () => {
  const h = forwardHeaders({}, new URL("http://example.com/"), null);
  assert.equal(h.get("x-forwarded-proto"), "http");
  assert.equal(h.get("x-forwarded-for"), null);
});

test("a redirect onto the origin address is moved onto the public address, other redirects are left alone", () => {
  const pub = new URL("https://example.com/blog/");
  assert.equal(rewriteLocation("http://wp.internal:8090/blog/x/", "http://wp.internal:8090", pub), "https://example.com/blog/x/");
  assert.equal(rewriteLocation("https://elsewhere.test/a", "http://wp.internal:8090", pub), "https://elsewhere.test/a");
  assert.equal(rewriteLocation("/blog/x/", "http://wp.internal:8090", pub), "/blog/x/");
});

test("the request is sent to the right origin with path and query kept, redirects not followed", async () => {
  const f = fakeFetch(() => new Response("ok", { status: 200 }));
  const r1 = await handle(new Request("https://example.com/blog/a/?s=x"), env, f);
  assert.equal(f.calls[0].url, "http://wp.internal:8090/blog/a/?s=x");
  assert.equal(f.calls[0].init.redirect, "manual");
  assert.equal(r1.headers.get("x-served-by"), "wordpress-origin");
  const r2 = await handle(new Request("https://example.com/about"), env, f);
  assert.equal(f.calls[1].url, "http://site.internal:8091/about");
  assert.equal(r2.headers.get("x-served-by"), "site-origin");
});

test("the origin address in a Location header never reaches the browser", async () => {
  const f = fakeFetch(() => new Response(null, { status: 301, headers: { location: "http://wp.internal:8090/blog/hello/" } }));
  const r = await handle(new Request("https://example.com/blog/?p=1"), env, f);
  assert.equal(r.status, 301);
  assert.equal(r.headers.get("location"), "https://example.com/blog/hello/");
});

test("with the rewrite switched off the origin address passes through (the lab uses this to show the fault)", async () => {
  const f = fakeFetch(() => new Response(null, { status: 301, headers: { location: "http://wp.internal:8090/blog/hello/" } }));
  const r = await handle(new Request("https://example.com/blog/?p=1"), { ...env, REWRITE_LOCATION: "off" }, f);
  assert.equal(r.headers.get("location"), "http://wp.internal:8090/blog/hello/");
});

test("a POST body reaches the origin and a GET carries none", async () => {
  const f = fakeFetch(() => new Response("ok"));
  await handle(new Request("https://example.com/blog/wp-login.php", { method: "POST", body: "log=a", headers: { "content-type": "application/x-www-form-urlencoded" } }), env, f);
  assert.ok(f.calls[0].init.body);
  await handle(new Request("https://example.com/blog/"), env, f);
  assert.equal(f.calls[1].init.body, undefined);
});

test("a 404 from an origin stays a 404", async () => {
  const f = fakeFetch(() => new Response("nope", { status: 404 }));
  const r = await handle(new Request("https://example.com/nothing"), env, f);
  assert.equal(r.status, 404);
});
