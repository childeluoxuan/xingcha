/* 星槎 · interactions */
(function () {
  "use strict";

  var root = document.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- theme ---------- */
  var stored = null;
  try { stored = localStorage.getItem("xc-theme"); } catch (e) {}
  if (stored === "night" || stored === "day") root.dataset.theme = stored;

  function syncThemeUI() {
    var night = root.dataset.theme === "night";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.setAttribute("aria-pressed", night ? "true" : "false");
      btn.setAttribute("aria-label", night ? "切换日间模式" : "切换夜读模式");
    });
    document.querySelectorAll("[data-theme-label]").forEach(function (el) {
      el.textContent = night ? "日读" : "夜读";
    });
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", night ? "#131210" : "#f4efe4");
  }
  syncThemeUI();

  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = root.dataset.theme === "night" ? "day" : "night";
      root.dataset.theme = next;
      try { localStorage.setItem("xc-theme", next); } catch (e) {}
      syncThemeUI();
      document.dispatchEvent(new CustomEvent("xc:theme", { detail: next }));
    });
  });

  /* ---------- sticky header ---------- */
  var head = document.querySelector("[data-head]");
  function onScrollHead() {
    if (!head) return;
    head.classList.toggle("is-stuck", window.scrollY > 12);
  }
  onScrollHead();
  window.addEventListener("scroll", onScrollHead, { passive: true });

  /* ---------- mobile menu ---------- */
  var menu = document.querySelector("[data-menu]");
  var openBtn = document.querySelector("[data-menu-open]");
  var closeBtn = document.querySelector("[data-menu-close]");
  function setMenu(open) {
    if (!menu) return;
    menu.hidden = !open;
    if (openBtn) openBtn.setAttribute("aria-expanded", open ? "true" : "false");
    document.body.style.overflow = open ? "hidden" : "";
    if (open && closeBtn) closeBtn.focus();
    if (!open && openBtn) openBtn.focus();
  }
  if (openBtn) openBtn.addEventListener("click", function () { setMenu(true); });
  if (closeBtn) closeBtn.addEventListener("click", function () { setMenu(false); });
  if (menu) {
    menu.querySelectorAll("a").forEach(function (a) {
      a.addEventListener("click", function () { setMenu(false); });
    });
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && menu && !menu.hidden) setMenu(false);
  });

  /* ---------- reveal on scroll ---------- */
  var revealItems = Array.prototype.slice.call(document.querySelectorAll(".reveal"));
  if (revealItems.length) {
    if (reduceMotion || !("IntersectionObserver" in window)) {
      revealItems.forEach(function (el) { el.classList.add("is-visible"); });
    } else {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          var el = entry.target;
          var siblings = Array.prototype.slice.call(el.parentNode.children).filter(function (n) {
            return n.classList && n.classList.contains("reveal");
          });
          var idx = Math.max(0, siblings.indexOf(el));
          el.style.transitionDelay = Math.min(idx * 55, 260) + "ms";
          el.classList.add("is-visible");
          io.unobserve(el);
        });
      }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
      revealItems.forEach(function (el) { io.observe(el); });
    }
  }

  /* ---------- constellation ---------- */
  var canvas = document.querySelector("[data-constellation]");
  if (canvas && canvas.getContext && !reduceMotion) {
    var ctx = canvas.getContext("2d");
    var points = [];
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var w = 0, h = 0;
    var raf = 0;
    var visible = true;

    var resize = function () {
      var rect = canvas.getBoundingClientRect();
      w = Math.max(1, rect.width);
      h = Math.max(1, rect.height);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      var count = Math.round(Math.min(56, Math.max(26, w / 9)));
      points = [];
      for (var i = 0; i < count; i++) {
        points.push({
          x: Math.random() * w,
          y: Math.random() * h,
          vx: (Math.random() - 0.5) * 0.16,
          vy: (Math.random() - 0.5) * 0.16,
          r: Math.random() * 1.5 + 0.8
        });
      }
    };

    var draw = function () {
      if (!visible) { raf = 0; return; }
      var night = root.dataset.theme === "night";
      ctx.clearRect(0, 0, w, h);
      var dot = night ? "rgba(236,229,214,0.62)" : "rgba(23,22,20,0.5)";
      var line = night ? "rgba(210,96,75," : "rgba(178,58,43,";

      for (var i = 0; i < points.length; i++) {
        var p = points[i];
        p.x += p.vx; p.y += p.vy;
        if (p.x < -10) p.x = w + 10; else if (p.x > w + 10) p.x = -10;
        if (p.y < -10) p.y = h + 10; else if (p.y > h + 10) p.y = -10;
      }
      for (var a = 0; a < points.length; a++) {
        for (var b = a + 1; b < points.length; b++) {
          var dx = points[a].x - points[b].x;
          var dy = points[a].y - points[b].y;
          var d2 = dx * dx + dy * dy;
          if (d2 < 15000) {
            var alpha = (1 - d2 / 15000) * 0.3;
            ctx.strokeStyle = line + alpha.toFixed(3) + ")";
            ctx.lineWidth = 0.7;
            ctx.beginPath();
            ctx.moveTo(points[a].x, points[a].y);
            ctx.lineTo(points[b].x, points[b].y);
            ctx.stroke();
          }
        }
      }
      for (var k = 0; k < points.length; k++) {
        var pt = points[k];
        ctx.fillStyle = k % 9 === 0 ? (night ? "rgba(210,96,75,0.9)" : "rgba(178,58,43,0.85)") : dot;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, pt.r, 0, Math.PI * 2);
        ctx.fill();
      }
      raf = window.requestAnimationFrame(draw);
    };

    resize();
    var ro = null;
    if ("ResizeObserver" in window) {
      ro = new ResizeObserver(function () { resize(); });
      ro.observe(canvas);
    } else {
      window.addEventListener("resize", resize);
    }
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[0].isIntersecting;
        if (visible && !raf) raf = window.requestAnimationFrame(draw);
      }, { threshold: 0 }).observe(canvas);
    }
    raf = window.requestAnimationFrame(draw);
  }

  /* ---------- archive ---------- */
  var archive = document.querySelector("[data-archive]");
  if (archive) {
    var cards = Array.prototype.slice.call(archive.querySelectorAll(".post-card"));
    var input = document.querySelector("[data-search]");
    var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
    var tagChips = Array.prototype.slice.call(document.querySelectorAll("[data-tag]"));
    var empty = document.querySelector("[data-empty]");
    var countEl = document.querySelector("[data-count]");
    var noteEl = document.querySelector("[data-query-note]");
    var state = { cat: "all", tag: "", q: "" };

    var apply = function () {
      var q = state.q.trim().toLowerCase();
      var shown = 0;
      cards.forEach(function (card) {
        var catOk = state.cat === "all" || card.getAttribute("data-cat") === state.cat;
        var tags = (card.getAttribute("data-tags") || "").split(",");
        var tagOk = !state.tag || tags.indexOf(state.tag) !== -1;
        var text = (card.textContent || "").toLowerCase();
        var qOk = !q || text.indexOf(q) !== -1;
        var ok = catOk && tagOk && qOk;
        card.hidden = !ok;
        if (ok) shown++;
      });
      if (countEl) countEl.textContent = shown + " 篇";
      if (empty) empty.hidden = shown !== 0;
      if (noteEl) {
        var bits = [];
        if (state.tag) bits.push("标签：" + state.tag);
        if (state.cat !== "all") {
          var active = chips.filter(function (c) { return c.getAttribute("data-filter") === state.cat; })[0];
          if (active) bits.push("专题：" + active.textContent.replace(/\d+/g, "").trim());
        }
        if (q) bits.push("关键词：" + state.q.trim());
        noteEl.textContent = bits.join("  ·  ");
      }
      chips.forEach(function (c) {
        c.classList.toggle("is-active", c.getAttribute("data-filter") === state.cat);
      });
      tagChips.forEach(function (t) {
        t.classList.toggle("is-active", t.getAttribute("data-tag") === state.tag);
      });
    };

    var syncUrl = function () {
      var params = new URLSearchParams();
      if (state.cat !== "all") params.set("cat", state.cat);
      if (state.tag) params.set("tag", state.tag);
      if (state.q.trim()) params.set("q", state.q.trim());
      var qs = params.toString();
      try { history.replaceState(null, "", qs ? "?" + qs : location.pathname); } catch (e) {}
    };

    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        state.cat = chip.getAttribute("data-filter");
        apply(); syncUrl();
      });
    });
    tagChips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        var tag = chip.getAttribute("data-tag");
        state.tag = state.tag === tag ? "" : tag;
        apply(); syncUrl();
      });
    });
    if (input) {
      var timer = 0;
      input.addEventListener("input", function () {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () {
          state.q = input.value;
          apply(); syncUrl();
        }, 90);
      });
    }

    var params = new URLSearchParams(location.search);
    if (params.get("cat")) state.cat = params.get("cat");
    if (params.get("tag")) state.tag = params.get("tag");
    if (params.get("q")) {
      state.q = params.get("q");
      if (input) input.value = state.q;
    }
    if (input && params.get("tag")) input.placeholder = "搜索含「" + params.get("tag") + "」的手记…";
    apply();

    document.addEventListener("keydown", function (e) {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      var tag = (document.activeElement && document.activeElement.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || document.activeElement.isContentEditable) return;
      e.preventDefault();
      if (input) input.focus();
    });
  }

  /* ---------- copy code / link ---------- */
  function copyText(text, done) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(); });
    } else {
      fallback();
    }
    function fallback() {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (e) {}
      document.body.removeChild(ta);
      done();
    }
  }

  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var block = btn.closest(".code-block");
      var code = block ? block.querySelector("pre") : null;
      if (!code) return;
      copyText(code.innerText, function () {
        var old = btn.textContent;
        btn.textContent = "已复制";
        btn.classList.add("is-done");
        window.setTimeout(function () {
          btn.textContent = old;
          btn.classList.remove("is-done");
        }, 1600);
      });
    });
  });

  document.querySelectorAll("[data-copy-link]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      copyText(location.href, function () {
        var label = btn.querySelector("span");
        if (!label) return;
        var old = label.textContent;
        label.textContent = "已复制";
        window.setTimeout(function () { label.textContent = old; }, 1600);
      });
    });
  });

  document.querySelectorAll("[data-filter-link]").forEach(function (el) {
    el.addEventListener("click", function () {
      var cat = el.getAttribute("data-filter-link");
      location.href = (location.pathname.indexOf("/article/") !== -1 ? "../archive.html" : "archive.html") + "?cat=" + encodeURIComponent(cat);
    });
  });

  /* ---------- reading progress + toc ---------- */
  var progress = document.querySelector("[data-progress]");
  var prose = document.querySelector("[data-prose]");
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll("[data-toc] a[href^='#']"));
  var headings = prose ? Array.prototype.slice.call(prose.querySelectorAll("h2, h3")) : [];

  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(function () {
      if (progress) {
        var doc = document.documentElement;
        var max = doc.scrollHeight - window.innerHeight;
        var ratio = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
        progress.style.width = (ratio * 100).toFixed(2) + "%";
      }
      if (tocLinks.length && headings.length) {
        var current = headings[0];
        for (var i = 0; i < headings.length; i++) {
          if (headings[i].getBoundingClientRect().top <= 150) current = headings[i];
          else break;
        }
        tocLinks.forEach(function (link) {
          link.classList.toggle("is-active", link.getAttribute("href") === "#" + current.id);
        });
      }
      ticking = false;
    });
  }
  onScroll();
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);

  /* ---------- cursor aura ---------- */
  var aura = document.querySelector("[data-aura]");
  if (aura && !reduceMotion && window.matchMedia("(pointer: fine)").matches) {
    var ax = 0, ay = 0, tx = 0, ty = 0, active = false, auraRaf = 0;
    var loop = function () {
      ax += (tx - ax) * 0.12;
      ay += (ty - ay) * 0.12;
      aura.style.transform = "translate3d(" + ax.toFixed(1) + "px," + ay.toFixed(1) + "px,0) translate(-50%,-50%)";
      if (Math.abs(tx - ax) > 0.4 || Math.abs(ty - ay) > 0.4) {
        auraRaf = window.requestAnimationFrame(loop);
      } else {
        auraRaf = 0;
      }
    };
    window.addEventListener("mousemove", function (e) {
      tx = e.clientX; ty = e.clientY;
      if (!active) {
        active = true;
        ax = tx; ay = ty;
        aura.style.opacity = "1";
      }
      if (!auraRaf) auraRaf = window.requestAnimationFrame(loop);
    }, { passive: true });
    document.addEventListener("mouseleave", function () { aura.style.opacity = "0"; active = false; });
  }

  /* ---------- year ---------- */
  document.querySelectorAll("[data-year]").forEach(function (el) {
    el.textContent = String(new Date().getFullYear());
  });
})();
