// ==UserScript==
// @name     Log Uploader (HvData)
// @version  1.0
// @match    https://hentaiverse.org/*
// @match    http://alt.hentaiverse.org/*
// @match    https://alt.hentaiverse.org/*
// @exclude  https://hentaiverse.org/isekai/*
// @exclude  http://alt.hentaiverse.org/isekai/*
// @exclude  https://alt.hentaiverse.org/isekai/*
// @grant    GM_addStyle
// @grant    unsafeWindow
// ==/UserScript==

(function () {
  'use strict';

  const DEFAULT_CONFIG = () => ({
    url: "https://hvdata.gisadan.dev/battle_logs",
    publish_at_dawn: false,
    hide_user: false
  });
  const config = DEFAULT_CONFIG();
  let didUpload = false;
  new MutationObserver(async () => {
    var _a;
    if (didUpload) {
      return;
    }
    const logHref = (_a = qa(document, "a[download]").filter(
      (el) => !!/log/i.test(el.textContent)
    )[0]) == null ? void 0 : _a.href;
    if (!logHref) {
      return;
    }
    didUpload = true;
    const logResp = await fetch(logHref);
    const lines = await logResp.json();
    const sorted = [];
    let buffer = [];
    const flushBuffer = () => {
      sorted.push(...buffer.reverse());
      buffer = [];
    };
    for (const ln of lines) {
      if (ln.startsWith("-----") || ln.startsWith("+++++")) {
        flushBuffer();
      } else {
        buffer.push(ln);
      }
    }
    flushBuffer();
    await fetch(config.url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(
        {
          log: sorted.join("\n"),
          id_user: "test",
          key_user: "123",
          publish_at_dawn: config.publish_at_dawn,
          hide_user: config.hide_user
        },
        null,
        2
      )
    });
  }).observe(document.body, {
    childList: true,
    subtree: true
  });
  function qa(el, selector) {
    return [...el.querySelectorAll(selector)];
  }

})();