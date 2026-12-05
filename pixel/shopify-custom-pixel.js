/* SlaySeason Signal: Shopify custom pixel.
   Paste into Shopify admin > Settings > Customer events > Add custom pixel.
   Runs in Shopify's pixel sandbox, so it reports commerce events only; clicks and scroll come from signal.js in the theme.
   No customer name, email, address or order contents are sent: only the event type, the page path, the ad's UTM tags and the order total. */
const COLLECTOR = "__COLLECTOR__";
const KEY = "__SITE_KEY__";

function sessionId() {
  return browser.sessionStorage.getItem("slay_sid").then((v) => {
    if (v) return v;
    const id = Math.random().toString(36).slice(2) + Date.now().toString(36);
    return browser.sessionStorage.setItem("slay_sid", id).then(() => id);
  });
}

function utmFrom(href) {
  try {
    const q = new URL(href).searchParams;
    return { utm_campaign: q.get("utm_campaign"), utm_content: q.get("utm_content") };
  } catch (e) { return {}; }
}

async function send(type, event, extra) {
  const loc = event.context.document.location;
  let utm = utmFrom(loc.href);
  for (const k of ["utm_campaign", "utm_content"]) {
    if (utm[k]) await browser.sessionStorage.setItem("slay_" + k, utm[k]);
    else utm[k] = await browser.sessionStorage.getItem("slay_" + k);
  }
  const body = Object.assign({ key: KEY, type, session: await sessionId(), page: loc.pathname }, utm, extra || {});
  fetch(COLLECTOR, { method: "POST", body: JSON.stringify(body), keepalive: true }).catch(() => {});
}

analytics.subscribe("page_viewed", (e) => send("page_view", e));
analytics.subscribe("product_added_to_cart", (e) => send("add_to_cart", e));
analytics.subscribe("checkout_started", (e) => send("checkout_started", e));
analytics.subscribe("checkout_completed", (e) =>
  send("purchase", e, { value: Number(e.data.checkout.totalPrice && e.data.checkout.totalPrice.amount) || null }));
