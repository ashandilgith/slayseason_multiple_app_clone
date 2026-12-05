/* SlaySeason Signal: heat-map script for the storefront theme.
   Sends page views, clicks (position as a share of page width and height) and the deepest scroll.
   Stores no cookie, IP address, user agent or typed text. Honours Do Not Track and window.SLAY_SIGNAL_CONSENT === false. */
(function () {
  var URL_ = "__COLLECTOR__", KEY = (document.currentScript && document.currentScript.dataset.key) || "__SITE_KEY__";
  if (navigator.doNotTrack === "1" || window.SLAY_SIGNAL_CONSENT === false) return;
  var sid;
  try { sid = sessionStorage.getItem("slay_sid") || (Math.random().toString(36).slice(2) + Date.now().toString(36)); sessionStorage.setItem("slay_sid", sid); }
  catch (e) { sid = Math.random().toString(36).slice(2); }
  var q = new URLSearchParams(location.search), utm = {};
  try {
    ["utm_campaign", "utm_content"].forEach(function (k) {
      var v = q.get(k) || sessionStorage.getItem("slay_" + k);
      if (v) { utm[k] = v; sessionStorage.setItem("slay_" + k, v); }
    });
  } catch (e) {}
  function send(ev) {
    ev.key = KEY; ev.session = sid; ev.page = location.pathname;
    ev.utm_campaign = utm.utm_campaign; ev.utm_content = utm.utm_content;
    var body = JSON.stringify(ev);
    if (!(navigator.sendBeacon && navigator.sendBeacon(URL_, new Blob([body], { type: "text/plain" }))))
      fetch(URL_, { method: "POST", body: body, keepalive: true, mode: "cors" }).catch(function () {});
  }
  function pageH() { return Math.max(document.documentElement.scrollHeight, document.body.scrollHeight, 1); }
  function label(el) {
    var t = el.closest("[data-signal]");
    if (t) return t.dataset.signal;
    var a = el.closest("button, a, [role=button], input[type=submit], summary, img");
    if (!a) return "dead_click";
    if (a.name === "add" || /add.to.cart/i.test(a.textContent || "")) return "add_to_cart";
    return (a.tagName.toLowerCase() + ":" + (a.id || (a.textContent || a.alt || "").trim().slice(0, 30))).slice(0, 80);
  }
  send({ type: "page_view" });
  document.addEventListener("click", function (e) {
    send({ type: "click", x: +(e.pageX / document.documentElement.scrollWidth).toFixed(3), y: +(e.pageY / pageH()).toFixed(4), element: label(e.target) });
  }, true);
  var deepest = 0, sent = false;
  function measure() { deepest = Math.max(deepest, Math.min(1, (window.scrollY + window.innerHeight) / pageH())); }
  window.addEventListener("scroll", measure, { passive: true }); measure();
  function flush() { if (sent) return; sent = true; send({ type: "scroll", depth: +deepest.toFixed(2) }); }
  window.addEventListener("pagehide", flush);
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "hidden") flush(); });
})();
