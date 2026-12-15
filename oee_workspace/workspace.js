"use strict";
/* Progressive navigation for the local learner session.
 *
 * Server-rendered pages remain the source of truth and work without this
 * script. When enhanced, same-origin links and POST forms fetch the next
 * page and swap header/main/footer in place instead of reloading the
 * document. Pairing, stop, and export keep their native submissions.
 *
 * Feedback is immediate: a thin progress bar and a busy mark on the clicked
 * control start on the click itself. Requests still running after a short
 * delay also show the global loading veil from the server-rendered layout.
 * A newer click, form, or Back press supersedes an in-flight request
 * instead of being ignored, and links prefetch on hover/focus so the main
 * study path (catalog, course, lesson) usually swaps from cache. */
(function () {
  if (!window.fetch || !window.DOMParser || !window.history ||
      typeof window.history.pushState !== "function") {
    return;
  }
  const PARTIAL = "X-OEE-Partial";
  const PREFETCH = "X-OEE-Prefetch";
  const EXCLUDED = ["session", "stop", "export"];
  const LOADING_DELAY_MS = 300;
  const PREFETCH_DELAY_MS = 150;
  const CACHE_LIMIT = 20;
  const CACHE_TTL_MS = 60000;
  let navToken = 0;
  let controller = null;
  let formPending = false;
  let loadingTimer = null;
  let dirty = false;
  let pendingLink = null;
  let pendingButton = null;
  let pendingButtonContent = null;
  let prefetchTimer = null;
  let hoverLink = null;
  const scrollByUrl = {};
  const docCache = new Map();
  const prefetching = new Map();
  let cacheVersion = 0;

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
    const path = scope && url.pathname.indexOf(scope) === 0
      ? url.pathname.slice(scope.length) : url.pathname;
    return path.split("/")[0];
  }

  function excluded(url) {
    return EXCLUDED.indexOf(firstSegment(url)) >= 0;
  }

  function routeLabel(url) {
    const labels = {
      "": "Loading home...",
      catalog: "Loading catalog...",
      course: "Loading course...",
      topic: "Loading lesson...",
      notes: "Loading notes...",
      evidence: "Loading evidence...",
      assessment: "Loading assessment...",
      attempt: "Loading attempt...",
      collaboration: "Loading collaboration...",
      search: "Loading search..."
    };
    const label = labels[firstSegment(url)];
    return label === undefined ? "Loading..." : label;
  }

  function showLoadingSoon(label) {
    if (loadingTimer !== null) {
      window.clearTimeout(loadingTimer);
      loadingTimer = null;
    }
    const bar = document.getElementById("oee-nav-progress");
    if (bar) {
      bar.hidden = false;
    }
    document.body.classList.add("oee-busy");
    loadingTimer = window.setTimeout(function () {
      loadingTimer = null;
      const text = document.getElementById("oee-loading-label");
      if (text) {
        text.textContent = label;
      }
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
    const bar = document.getElementById("oee-nav-progress");
    if (bar) {
      bar.hidden = true;
    }
    document.body.removeAttribute("aria-busy");
    document.body.classList.remove("oee-busy");
  }

  function clearLinkMark() {
    if (pendingLink) {
      pendingLink.classList.remove("oee-nav-pending");
      pendingLink = null;
    }
  }

  function restoreButton() {
    if (!pendingButton) {
      return;
    }
    pendingButton.disabled = false;
    if (pendingButton.tagName === "BUTTON") {
      if (pendingButtonContent !== null) {
        pendingButton.innerHTML = pendingButtonContent;
      }
    } else {
      pendingButton.value = pendingButtonContent || "";
    }
    pendingButton.classList.remove("oee-busy-button");
    pendingButton = null;
    pendingButtonContent = null;
  }

  function markLink(link) {
    clearLinkMark();
    pendingLink = link;
    link.classList.add("oee-nav-pending");
  }

  function markButton(button) {
    restoreButton();
    if (!button) {
      return;
    }
    pendingButton = button;
    button.disabled = true;
    button.classList.add("oee-busy-button");
    if (button.tagName === "BUTTON") {
      pendingButtonContent = button.innerHTML;
      button.insertAdjacentHTML(
        "beforeend", '<span class="oee-btn-spinner" aria-hidden="true"></span>');
    } else {
      pendingButtonContent = button.value;
      button.value = "Saving...";
    }
  }

  /* Start a request, superseding any in flight. Returns its token; only the
   * newest token may swap the document or hide the indicators. */
  function beginRequest(label) {
    navToken += 1;
    if (controller) {
      controller.abort();
    }
    controller = typeof window.AbortController === "function"
      ? new window.AbortController() : null;
    showLoadingSoon(label);
    return navToken;
  }

  function endRequest(token) {
    if (token !== navToken) {
      return;
    }
    hideLoading();
    controller = null;
    clearLinkMark();
    restoreButton();
  }

  function isCurrent(token) {
    return token === navToken;
  }

  function isAbort(error) {
    return !!error && error.name === "AbortError";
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
      if (!current || !fresh || current.outerHTML === fresh.outerHTML) {
        return;
      }
      const node = document.importNode(fresh, true);
      if (selector === "main#main") {
        node.classList.add("oee-nav-enter");
      }
      current.replaceWith(node);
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

  function focusHeading() {
    const main = document.querySelector("main#main");
    const target = main ? main.querySelector("h1, h2") || main : null;
    if (target) {
      if (!target.hasAttribute("tabindex")) {
        target.setAttribute("tabindex", "-1");
      }
      target.focus({ preventScroll: true });
    }
  }

  function announce(text) {
    const live = document.getElementById("oee-announcer");
    if (!live || !text) {
      return;
    }
    live.textContent = "";
    window.setTimeout(function () {
      live.textContent = text;
    }, 40);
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
      return;
    }
    if (location.pathname === previousPath) {
      return;
    }
    const scope = scopePrefix();
    const previousSegment = scope && previousPath.indexOf(scope) === 0
      ? previousPath.slice(scope.length).split("/")[0] : "";
    /* Filtering within the catalog keeps the reader's place in the list. */
    if (previousSegment === "catalog" &&
        firstSegment(new URL(location.href)) === "catalog") {
      return;
    }
    window.scrollTo(0, 0);
  }

  async function fetchDoc(url, init) {
    const response = await window.fetch(url, Object.assign(
      { credentials: "same-origin", headers: {} }, init || {}));
    const text = await response.text();
    const doc = new DOMParser().parseFromString(text, "text/html");
    return { response: response, doc: doc };
  }

  function cacheKey(url) {
    const clean = new URL(url.href);
    clean.hash = "";
    return clean.href;
  }

  function cachedDoc(url) {
    const key = cacheKey(url);
    const entry = docCache.get(key);
    if (!entry) {
      return null;
    }
    if (entry.version !== cacheVersion || Date.now() > entry.expires) {
      docCache.delete(key);
      return null;
    }
    docCache.delete(key);
    docCache.set(key, entry);
    return entry.doc;
  }

  function storeDoc(url, doc) {
    const key = cacheKey(url);
    docCache.delete(key);
    docCache.set(key, {
      doc: doc, expires: Date.now() + CACHE_TTL_MS, version: cacheVersion
    });
    while (docCache.size > CACHE_LIMIT) {
      docCache.delete(docCache.keys().next().value);
    }
  }

  function clearDocCache() {
    cacheVersion += 1;
    docCache.clear();
    prefetching.clear();
  }

  function prefetch(url) {
    const key = cacheKey(url);
    if (cachedDoc(url) || prefetching.has(key)) {
      return;
    }
    const version = cacheVersion;
    const promise = (async function () {
      try {
        const result = await fetchDoc(url, {
          headers: { [PARTIAL]: "1", [PREFETCH]: "1" }
        });
        if (version === cacheVersion && enhancedPage(result.doc)) {
          storeDoc(url, result.doc);
          return result.doc;
        }
      } catch (error) {
        return null;
      }
      return null;
    })();
    prefetching.set(key, promise);
    promise.then(function () {
      if (prefetching.get(key) === promise) {
        prefetching.delete(key);
      }
    });
  }

  function schedulePrefetch(link) {
    if (!link || hoverLink === link) {
      return;
    }
    hoverLink = link;
    if (prefetchTimer !== null) {
      window.clearTimeout(prefetchTimer);
      prefetchTimer = null;
    }
    const url = new URL(link.href, location.href);
    /* The collaboration panel changes on the host's behalf; never prefetch
       a stale copy of its approval queue. */
    if (!inScope(url) || excluded(url) || cachedDoc(url) ||
        firstSegment(url) === "collaboration") {
      return;
    }
    prefetchTimer = window.setTimeout(function () {
      prefetchTimer = null;
      prefetch(url);
    }, PREFETCH_DELAY_MS);
  }

  function cancelScheduledPrefetch() {
    hoverLink = null;
    if (prefetchTimer !== null) {
      window.clearTimeout(prefetchTimer);
      prefetchTimer = null;
    }
  }

  async function loadDoc(url, signal) {
    const cached = cachedDoc(url);
    if (cached) {
      return { doc: cached, finalUrl: url, cached: true };
    }
    const pendingPrefetch = prefetching.get(cacheKey(url));
    if (pendingPrefetch) {
      const doc = await pendingPrefetch;
      if (doc) {
        return { doc: doc, finalUrl: url, cached: true };
      }
    }
    const result = await fetchDoc(url, {
      headers: { [PARTIAL]: "1" }, signal: signal
    });
    const finalUrl = result.response.url ? new URL(result.response.url) : url;
    return { doc: result.doc, finalUrl: finalUrl, cached: false };
  }

  /* A cache-hit navigation makes no request, so its (prefetch-ignored)
     topic render never reached the server. After a committed swap to a
     lesson, signal that view with a plain partial fetch whose response
     is discarded; the server records it for lesson following (WSC-009).
     Fresh fetches already recorded their render and skip the signal. */
  function noteCommittedLesson() {
    const scope = scopePrefix();
    if (!scope || location.pathname.indexOf(scope) !== 0) {
      return;
    }
    const parts = location.pathname.slice(scope.length).split("/");
    if (parts[0] !== "topic" || parts.length !== 4) {
      return;
    }
    try {
      window.fetch(location.href, {
        credentials: "same-origin", headers: { [PARTIAL]: "1" }
      }).then(function (response) {
        return response.text();
      }).catch(function () { /* lesson following is advisory */ });
    } catch (error) { /* lesson following is advisory */ }
  }

  async function navigate(url, options, link) {
    if (!leaveDirtyNote()) {
      return;
    }
    cancelScheduledPrefetch();
    const token = beginRequest(routeLabel(url));
    if (link) {
      markLink(link);
    }
    const previousUrl = location.href;
    const previousPath = location.pathname;
    scrollByUrl[previousUrl] = window.scrollY;
    try {
      const loaded = await loadDoc(
        url, controller ? controller.signal : undefined);
      if (!isCurrent(token)) {
        return;
      }
      if (!enhancedPage(loaded.doc)) {
        location.assign(scopePrefix() || url.href);
        return;
      }
      storeDoc(url, loaded.doc);
      if (loaded.finalUrl.href !== url.href) {
        storeDoc(loaded.finalUrl, loaded.doc);
      }
      swapDocument(loaded.doc);
      if (options.push) {
        window.history.pushState({}, "", loaded.finalUrl.href);
      }
      settleScroll(options, previousPath);
      focusHeading();
      announce(document.title);
      if (loaded.cached) {
        noteCommittedLesson();
      }
    } catch (error) {
      if (!isCurrent(token) || isAbort(error)) {
        return;
      }
      location.assign(url.href);
    } finally {
      endRequest(token);
    }
  }

  async function submitForm(form, url, submitter) {
    const isNoteForm = !!form.querySelector('textarea[name="text"]');
    if (!isNoteForm && !leaveDirtyNote()) {
      return;
    }
    const token = beginRequest(isNoteForm ? "Saving note..." : "Saving...");
    markButton(submitter || form.querySelector(
      'button[type="submit"], button:not([type]), input[type="submit"]'));
    const previousPath = location.pathname;
    const activeName = document.activeElement &&
      document.activeElement.name ? document.activeElement.name : "";
    formPending = true;
    try {
      const body = new URLSearchParams(new FormData(form));
      const result = await fetchDoc(url, {
        method: "POST",
        body: body,
        headers: { [PARTIAL]: "1" },
        signal: controller ? controller.signal : undefined
      });
      if (!isCurrent(token)) {
        return;
      }
      if (!enhancedPage(result.doc)) {
        location.assign(scopePrefix() || url.href);
        return;
      }
      clearDocCache();
      swapDocument(result.doc);
      const target = typeof result.response.headers.get === "function"
        ? result.response.headers.get("X-OEE-Target") : null;
      if (target) {
        window.history.pushState({}, "", new URL(target, location.href).href);
      }
      settleScroll({}, previousPath);
      if (location.pathname === previousPath) {
        if (!restoreFocus(activeName) &&
            !restoreFocus(isNoteForm ? "text" : "")) {
          focusHeading();
        }
      } else {
        focusHeading();
        announce(document.title);
      }
    } catch (error) {
      if (!isCurrent(token) || isAbort(error)) {
        return;
      }
      form.submit();
    } finally {
      formPending = false;
      endRequest(token);
    }
  }

  document.addEventListener("input", function (event) {
    const target = event.target;
    if (target && target.name === "text" && target.tagName === "TEXTAREA") {
      dirty = target.value !== target.defaultValue;
    }
  });

  document.addEventListener("mouseover", function (event) {
    const link = event.target && event.target.closest
      ? event.target.closest("a[href]") : null;
    if (link && !(link.target && link.target !== "_self") &&
        !link.hasAttribute("download")) {
      schedulePrefetch(link);
    }
  });

  document.addEventListener("mouseout", function (event) {
    if (hoverLink && !(event.relatedTarget &&
        hoverLink.contains(event.relatedTarget))) {
      cancelScheduledPrefetch();
    }
  });

  document.addEventListener("focusin", function (event) {
    const link = event.target && event.target.closest
      ? event.target.closest("a[href]") : null;
    if (link && !(link.target && link.target !== "_self") &&
        !link.hasAttribute("download")) {
      schedulePrefetch(link);
    }
  });

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0 ||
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
    navigate(url, { push: true }, link);
  });

  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) {
      return;
    }
    if (formPending) {
      event.preventDefault();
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
    submitForm(form, url, event.submitter);
  });

  window.addEventListener("popstate", function () {
    navigate(new URL(location.href), {
      push: false,
      scrollY: scrollByUrl[location.href]
    });
  });

  /* While the collaboration panel is open, poll it so join requests and
     role changes appear without a reload. A poll never swaps the panel
     while the host is focused on one of its controls. */
  function pollCollaborationPanel() {
    const panel = document.querySelector("[data-collab-panel]");
    if (!panel || formPending || document.hidden) {
      return;
    }
    /* The host can pause live updates (WSC-013): while paused, polls skip
       entirely so presence/chat queues stay put until resumed or refreshed. */
    const pause = document.querySelector("#collab-chat-pause");
    if (pause && pause.checked) {
      return;
    }
    const active = document.activeElement;
    if (active && panel.contains(active) &&
        /^(INPUT|SELECT|TEXTAREA|BUTTON|A)$/.test(active.tagName)) {
      return;
    }
    const url = new URL(location.href);
    url.hash = "";
    fetchDoc(url, { headers: { [PARTIAL]: "1" } }).then(function (result) {
      if (formPending || !enhancedPage(result.doc)) {
        return;
      }
      /* Re-check focus at swap time, not just fetch time: the host may
         have tabbed into a panel control while the poll was in flight. */
      const panelNow = document.querySelector("[data-collab-panel]");
      const pauseNow = document.querySelector("#collab-chat-pause");
      const activeNow = document.activeElement;
      if (!panelNow || (pauseNow && pauseNow.checked) ||
          (activeNow && panelNow.contains(activeNow) &&
          /^(INPUT|SELECT|TEXTAREA|BUTTON|A)$/.test(activeNow.tagName))) {
        return;
      }
      const current = document.querySelector("main#main");
      const fresh = result.doc.querySelector("main#main");
      if (!current || !fresh || current.innerHTML === fresh.innerHTML) {
        return;
      }
      swapDocument(result.doc);
      announce("Collaboration panel updated.");
    }).catch(function () { /* the next poll retries; local study is unaffected */ });
  }
  window.setInterval(pollCollaborationPanel, 5000);
})();
