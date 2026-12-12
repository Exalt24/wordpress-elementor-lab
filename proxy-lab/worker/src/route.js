// LIFESPAN: permanent
// The routing and header rules of the proxy Worker, kept apart from the Worker entry so they can be tested with a fake fetch.
// One public host serves two origins: /blog and everything under it goes to WordPress, every other path goes to the main site.

export function pickOrigin(pathname) {
  // "/blog" and "/blog/..." only: "/blogger" and "/blog-archive" belong to the main site
  return pathname === "/blog" || pathname.startsWith("/blog/") ? "wp" : "site";
}

export function originBase(env, which) {
  return (which === "wp" ? env.WP_ORIGIN : env.SITE_ORIGIN).replace(/\/+$/, "");
}

// Headers the origin must see: the public scheme and host, so WordPress builds public URLs and does not redirect to itself.
export function forwardHeaders(incoming, publicUrl, clientIp) {
  const h = new Headers(incoming);
  h.delete("host");
  h.set("x-forwarded-proto", publicUrl.protocol.replace(":", ""));
  h.set("x-forwarded-host", publicUrl.host);
  if (clientIp) h.set("x-forwarded-for", clientIp);
  return h;
}

// A redirect from an origin that names the origin's own address is moved onto the public address, so the browser never leaves the public host.
export function rewriteLocation(location, originBaseUrl, publicUrl) {
  if (!location) return location;
  if (location.startsWith(originBaseUrl)) {
    return publicUrl.origin + location.slice(originBaseUrl.length);
  }
  return location;
}

export async function handle(request, env, doFetch = fetch) {
  const publicUrl = new URL(request.url);
  const which = pickOrigin(publicUrl.pathname);
  const base = originBase(env, which);
  const target = base + publicUrl.pathname + publicUrl.search;
  const init = {
    method: request.method,
    headers: forwardHeaders(request.headers, publicUrl, request.headers.get("cf-connecting-ip")),
    redirect: "manual",
  };
  if (request.method !== "GET" && request.method !== "HEAD") init.body = request.body;
  const originResponse = await doFetch(target, init);
  const headers = new Headers(originResponse.headers);
  const location = headers.get("location");
  if (location && env.REWRITE_LOCATION !== "off") {
    headers.set("location", rewriteLocation(location, base, publicUrl));
  }
  headers.set("x-served-by", which === "wp" ? "wordpress-origin" : "site-origin");
  return new Response(originResponse.body, {
    status: originResponse.status,
    statusText: originResponse.statusText,
    headers,
  });
}
