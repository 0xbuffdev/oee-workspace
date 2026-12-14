"use strict";
/* Progressive navigation for the local learner session.
 *
 * Server-rendered pages remain the source of truth and work without this
 * script. When enhanced, same-origin links and POST forms fetch the next
 * page and swap header/main/footer in place instead of reloading the
 * document. Pairing, stop, and export keep their native submissions.
 * Requests still running after a short delay show the global loading
 * indicator from the server-rendered layout. */
(function () {
  if (!window.fetch || !window.DOMParser || !window.history ||
      typeof window.history.pushState !== "function") {
    return;
  }
  const PARTIAL = "X-OEE-Partial";
  const EXCLUDED = ["session", "stop", "export"];
  const LOADING_DELAY_MS = 300;
  let pending = false;
  let dirty = false;
  let loadingTimer = null;
  const scrollByUrl = {};

  function scopePrefix() {
    const match = location.pathname.match(/^\/w\/[a-f0-9]+\//);
    return match ? match[0] : null;
  }

  function inScope(url) {
    const scope = scopePrefix();
    return !!scope && url.origin === location.origin &&
      url.pathname.indexOf(scope) === 0;
  }

  function firstSegment(url) {
    const scope = scopePrefix();
    return url.pathname.slice(scope.length).split("/")[0];
  }

  function excluded(url) {
    return EXCLUDED.indexOf(firstSegment(url)) >= 0;
  }

  function showLoadingSoon() {
    hideLoading();
    loadingTimer = window.setTimeout(function () {
      loadingTimer = null;
      const loading = document.getElementById("oee-loading");
      if (loading) {
        loading.hidden = false;
      }
      document.body.setAttribute("aria-busy", "true");
    }, LOADING_DELAY_MS);
  }

  function hideLoading() {
    if (loadingTimer !== null) {
      window.clearTimeout(loadingTimer);
      loadingTimer = null;
    }
    const loading = document.getElementById("oee-loading");
    if (loading) {
      loading.hidden = true;
    }
    document.body.removeAttribute("aria-busy");
  }

  function leaveDirtyNote() {
    if (!dirty) {
      return true;
    }
    try {
      return window.confirm("Leave this note without saving your changes?");
    } catch (error) {
      return true;
    }
  }

  function swapDocument(sourceDoc) {
    ["header", "main#main", "footer"].forEach(function (selector) {
      const current = document.querySelector(selector);
      const fresh = sourceDoc.querySelector(selector);
      if (current && fresh) {
        current.replaceWith(document.importNode(fresh, true));
      }
    });
    document.title = sourceDoc.title;
    const theme = sourceDoc.documentElement.getAttribute("data-theme");
    if (theme) {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    dirty = false;
  }

  function enhancedPage(sourceDoc) {
    return !!sourceDoc.querySelector("header") &&
      !!sourceDoc.querySelector("main#main");
  }

  function focusMain() {
    const main = document.querySelector("main#main");
    if (main) {
      main.focus({ preventScroll: true });
    }
  }

  function restoreFocus(name) {
    if (!name) {
      return false;
    }
    const field = document.querySelector('[name="' + name.replace(/"/g, "") + '"]');
    if (field && typeof field.focus === "function") {
      field.focus({ preventScroll: true });
      return true;
    }
    return false;
  }

  function settleScroll(options, previousPath) {
    if (typeof options.scrollY === "number") {
      window.scrollTo(0, options.scrollY);
    } else if (location.pathname !== previousPath) {
      window.scrollTo(0, 0);
    }
  }

  async function fetchDoc(url, init) {
    const response = await window.fetch(url, Object.assign(
      { credentials: "same-origin", headers: {} }, init || {}));
    const text = await response.text();
    const doc = new DOMParser().parseFromString(text, "text/html");
    return { response: response, doc: doc };
  }

  async function navigate(url, options) {
    if (pending || !leaveDirtyNote()) {
      return;
    }
    pending = true;
    showLoadingSoon();
    const previousUrl = location.href;
    const previousPath = location.pathname;
    scrollByUrl[previousUrl] = window.scrollY;
    try {
      const result = await fetchDoc(url, { headers: { [PARTIAL]: "1" } });
      if (!enhancedPage(result.doc)) {
        location.assign(scopePrefix() || url.href);
        return;
      }
      swapDocument(result.doc);
      const finalUrl = result.response.url ? new URL(result.response.url) : url;
      if (options.push) {
        window.history.pushState({}, "", finalUrl.href);
      }
      settleScroll(options, previousPath);
      focusMain();
    } catch (error) {
      location.assign(url.href);
    } finally {
      hideLoading();
      pending = false;
    }
  }

  async function submitForm(form, url) {
    if (pending) {
      return;
    }
    const isNoteForm = !!form.querySelector('textarea[name="text"]');
    if (!isNoteForm && !leaveDirtyNote()) {
      return;
    }
    pending = true;
    showLoadingSoon();
    const previousPath = location.pathname;
    const activeName = document.activeElement &&
      document.activeElement.name ? document.activeElement.name : "";
    try {
      const body = new URLSearchParams(new FormData(form));
      const result = await fetchDoc(url, {
        method: "POST",
        body: body,
        headers: { [PARTIAL]: "1" }
      });
      if (!enhancedPage(result.doc)) {
        location.assign(scopePrefix() || url.href);
        return;
      }
      swapDocument(result.doc);
      const target = typeof result.response.headers.get === "function"
        ? result.response.headers.get("X-OEE-Target") : null;
      if (target) {
        window.history.pushState({}, "", new URL(target, location.href).href);
      }
      settleScroll({}, previousPath);
      if (location.pathname === previousPath) {
        if (!restoreFocus(activeName)) {
          restoreFocus(isNoteForm ? "text" : "");
        }
      } else {
        focusMain();
      }
    } catch (error) {
      form.submit();
    } finally {
      hideLoading();
      pending = false;
    }
  }

  document.addEventListener("input", function (event) {
    const target = event.target;
    if (target && target.name === "text" && target.tagName === "TEXTAREA") {
      dirty = target.value !== target.defaultValue;
    }
  });

  document.addEventListener("click", function (event) {
    if (pending || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    const link = event.target && event.target.closest
      ? event.target.closest("a[href]") : null;
    if (!link || (link.target && link.target !== "_self") ||
        link.hasAttribute("download")) {
      return;
    }
    const url = new URL(link.href, location.href);
    if (!inScope(url)) {
      return;
    }
    if (url.pathname === location.pathname &&
        url.search === location.search && url.hash) {
      return;
    }
    event.preventDefault();
    navigate(url, { push: true });
  });

  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (pending || !(form instanceof HTMLFormElement)) {
      if (pending) {
        event.preventDefault();
      }
      return;
    }
    if ((form.method || "get").toLowerCase() !== "post") {
      return;
    }
    const url = new URL(form.action, location.href);
    if (!inScope(url) || excluded(url)) {
      return;
    }
    event.preventDefault();
    submitForm(form, url);
  });

  window.addEventListener("popstate", function () {
    if (pending) {
      return;
    }
    navigate(new URL(location.href), {
      push: false,
      scrollY: scrollByUrl[location.href]
    });
  });
})();
