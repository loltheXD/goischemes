// Optional relay for GOIR requests from GitHub Actions.
// Deploy as a Cloudflare Worker, then set repository variable GOIR_URL to the
// Worker URL and optional secret GOIR_PROXY_TOKEN to a shared secret.

const TARGET = "https://goir.ap.gov.in/reports.aspx";

export default {
  async fetch(request, env) {
    const token = env.PROXY_TOKEN || "";
    if (token && request.headers.get("x-proxy-token") !== token) {
      return new Response("Forbidden", { status: 403 });
    }
    if (!["GET", "POST", "HEAD"].includes(request.method)) {
      return new Response("Method not allowed", { status: 405 });
    }

    const outgoing = new Headers();
    for (const [key, value] of request.headers) {
      const k = key.toLowerCase();
      if ([
        "host", "cf-connecting-ip", "cf-ipcountry", "x-forwarded-for",
        "x-real-ip", "x-proxy-token",
      ].includes(k)) continue;
      outgoing.set(key, value);
    }
    outgoing.set("Referer", "https://goir.ap.gov.in/reports.aspx");
    outgoing.set("Origin", "https://goir.ap.gov.in");

    let body;
    if (request.method !== "GET" && request.method !== "HEAD") {
      body = await request.arrayBuffer();
    }

    let upstream;
    try {
      upstream = await fetch(TARGET, {
        method: request.method,
        headers: outgoing,
        body,
        redirect: "follow",
      });
    } catch (error) {
      return new Response(`Upstream error: ${error}`, { status: 502 });
    }

    const headers = new Headers();
    for (const [key, value] of upstream.headers) {
      const k = key.toLowerCase();
      if (["content-encoding", "content-length", "transfer-encoding", "connection", "set-cookie"].includes(k)) continue;
      headers.set(key, value);
    }

    const rawCookie = upstream.headers.get("set-cookie");
    const cookies = typeof upstream.headers.getSetCookie === "function"
      ? upstream.headers.getSetCookie()
      : (rawCookie ? [rawCookie] : []);
    for (const cookie of cookies) {
      // Bind cookies to the Worker host, not goir.ap.gov.in.
      const cleaned = cookie
        .split(";")
        .filter((part) => !/^\s*domain=/i.test(part))
        .join(";");
      headers.append("set-cookie", cleaned);
    }

    const buffer = await upstream.arrayBuffer();
    return new Response(buffer, { status: upstream.status, headers });
  },
};
