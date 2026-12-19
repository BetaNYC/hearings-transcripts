/* The site search page (search.html; scripts/build_search.py; issue #73).
   Reads ?q= from the address, puts it in the top bar's search box, and searches the index in
   pagefind/<body>/ with Pagefind's JavaScript API, one index per body (bodies.json order), showing ten
   results per body with a button for ten more. A submit from the bar on this page searches in
   place and updates the address. The counts are announced in #search-status (role=status).
   Hand-written, not generated. Fetches only files on this site. */
(function () {
  "use strict";
  var PER = 10;
  var data = JSON.parse(document.getElementById("search-data").textContent);
  var status = document.getElementById("search-status");
  var out = document.getElementById("search-results");
  var input = document.getElementById("site-search-q");
  var form = input && input.form;
  var loaded = {};
  var run = 0;

  // Each body has its own index, pagefind/<body slug>/ (one Pagefind instance per body).
  function load(slug) {
    if (!loaded[slug]) {
      loaded[slug] = import(new URL("pagefind/" + slug + "/pagefind.js", document.baseURI).href).then(function (pf) {
        return pf.options({ excerptLength: 26 }).then(function () { return pf; });
      });
    }
    return loaded[slug];
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }

  // Pagefind's excerpt is HTML with <mark> around the hits. Keep the text and the marks, nothing else.
  function excerpt(htmlText) {
    var p = el("p", "excerpt");
    var doc = new DOMParser().parseFromString("<body>" + htmlText + "</body>", "text/html");
    doc.body.childNodes.forEach(function (n) {
      if (n.nodeType === 3) p.appendChild(document.createTextNode(n.textContent));
      else if (n.nodeName === "MARK") p.appendChild(el("mark", "", n.textContent));
      else p.appendChild(document.createTextNode(n.textContent));
    });
    p.insertBefore(document.createTextNode("\u2026"), p.firstChild);
    p.appendChild(document.createTextNode("\u2026"));
    return p;
  }

  function item(r) {
    var m = r.meta;
    var li = el("li");
    var title = el("p", "rt");
    var a = el("a", "", m.title);
    a.href = m.href;
    title.appendChild(a);
    li.appendChild(title);
    var meta = el("p", "rmeta");
    meta.appendChild(el("span", "kind", data.types[m.type] || m.label || "Result"));
    meta.appendChild(document.createTextNode(" "));
    if (m.type === "turn") {
      var who = m.speaker + (m.role ? " (" + m.role + ")" : "") + (m.uncertain ? ", name not certain" : "");
      meta.appendChild(document.createTextNode(who + ", at " + m.time + " in the recording"));
    } else if (m.type === "document") {
      meta.appendChild(document.createTextNode("Listed for "));
      var ma = el("a", "", m.meeting);
      ma.href = m.mhref;
      meta.appendChild(ma);
    } else if (m.detail || m.when) {
      meta.appendChild(document.createTextNode(m.detail || m.when));
    }
    li.appendChild(meta);
    if (r.excerpt) li.appendChild(excerpt(r.excerpt));
    return li;
  }

  function group(body, search, mine) {
    var sec = el("section", "search-group");
    sec.setAttribute("aria-labelledby", "r-" + body.slug);
    var h = el("h2");
    h.id = "r-" + body.slug;
    h.appendChild(document.createTextNode(body.name + " "));
    var n = search.results.length;
    h.appendChild(el("span", "count", "(" + n + " result" + (n === 1 ? "" : "s") + ")"));
    sec.appendChild(h);
    var list = el("ol", "results");
    sec.appendChild(list);
    var shown = 0;
    var more = el("button", "button secondary more");
    more.type = "button";
    function next(focus) {
      var batch = search.results.slice(shown, shown + PER);
      shown += batch.length;
      return Promise.all(batch.map(function (r) { return r.data(); })).then(function (rows) {
        if (mine !== run) return;
        var first = null;
        rows.forEach(function (r) {
          var li = item(r);
          list.appendChild(li);
          first = first || li.querySelector("a");
        });
        var left = Math.min(PER, n - shown);
        more.hidden = left <= 0;
        more.textContent = "Show " + left + " more " + body.short + " result" + (left === 1 ? "" : "s");
        if (focus && first) first.focus();
      });
    }
    more.addEventListener("click", function () { next(true); });
    sec.appendChild(more);
    return next(false).then(function () { return sec; });
  }

  function search(q) {
    var mine = ++run;
    out.textContent = "";
    q = q.trim();
    if (!q) {
      status.textContent = "Type a word or phrase in the search box at the top of the page.";
      return;
    }
    document.title = "Search: " + q + " \u00b7 " + document.title.split(" \u00b7 ").slice(-2).join(" \u00b7 ");
    status.textContent = "Searching\u2026";
    Promise.all(data.bodies.map(function (b) {
      return load(b.slug).then(function (pf) { return pf.search(q); });
    })).then(function (all) {
      if (mine !== run) return;
      var total = 0;
      var parts = [];
      var pending = [];
      data.bodies.forEach(function (b, i) {
        var s = all[i];
        if (!s || !s.results.length) return;
        total += s.results.length;
        parts.push(s.results.length + " in " + b.short);
        pending.push(group(b, s, mine));
      });
      return Promise.all(pending).then(function (secs) {
        if (mine !== run) return;
        secs.forEach(function (s) { out.appendChild(s); });
        status.textContent = total
          ? total + " result" + (total === 1 ? "" : "s") + " for \u201c" + q + "\u201d: " + parts.join(", ") + "."
          : "No results for \u201c" + q + "\u201d. Try fewer or different words.";
      });
    }).catch(function () {
      if (mine !== run) return;
      status.textContent = "The search could not load. Try again, or browse each body\u2019s page from the menu.";
    });
  }

  var q = new URLSearchParams(location.search).get("q") || "";
  if (input) input.value = q;
  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = input.value.trim();
      history.pushState(null, "", v ? "?q=" + encodeURIComponent(v) : location.pathname);
      search(v);
    });
  }
  window.addEventListener("popstate", function () {
    var v = new URLSearchParams(location.search).get("q") || "";
    if (input) input.value = v;
    search(v);
  });
  search(q);
})();
