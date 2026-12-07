/* Melhorias opcionais: a loja funciona sem JavaScript. */
(function () {
  "use strict";

  var desktop = window.matchMedia("(min-width: 960px)");

  // ---- Gaveta de filtros (celular) ----
  var panel = document.getElementById("filters");
  var overlay = document.querySelector(".overlay");
  var openBtn = document.querySelector("[data-filters-open]");

  function setFilters(open) {
    if (!panel) return;
    panel.classList.toggle("is-open", open);
    if (overlay) overlay.hidden = !open;
    document.body.classList.toggle("no-scroll", open);
    if (openBtn) openBtn.setAttribute("aria-expanded", String(open));
    if (open) {
      var first = panel.querySelector("input, button");
      if (first) first.focus();
    } else if (openBtn) {
      openBtn.focus();
    }
  }
  if (openBtn) openBtn.addEventListener("click", function () { setFilters(true); });
  document.querySelectorAll("[data-filters-close]").forEach(function (el) {
    el.addEventListener("click", function () { setFilters(false); });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && panel && panel.classList.contains("is-open")) setFilters(false);
  });

  // ---- Aplicar filtros automaticamente (só no computador) ----
  var form = document.getElementById("filters-form");
  var timer;
  function submitSoon() {
    clearTimeout(timer);
    timer = setTimeout(function () { form.submit(); }, 350);
  }
  if (form) {
    form.addEventListener("change", function () { if (desktop.matches) submitSoon(); });
    var sort = document.querySelector("select[data-autosubmit]");
    if (sort) sort.addEventListener("change", function () { form.submit(); });
  }

  // ---- Galeria do produto ----
  var main = document.getElementById("gallery-main");
  var thumbs = document.querySelectorAll("[data-gallery-thumb]");
  thumbs.forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (!main) return;
      e.preventDefault();
      main.src = a.getAttribute("href");
      thumbs.forEach(function (t) { t.removeAttribute("aria-current"); });
      a.setAttribute("aria-current", "true");
    });
  });

  // ---- Seletor de quantidade ----
  var qty = document.querySelector("[data-qty]");
  if (qty) {
    var input = qty.querySelector("input");
    var max = parseInt(qty.getAttribute("data-max"), 10) || 1;
    function clamp(v) { return Math.min(Math.max(v || 1, 1), max); }
    qty.querySelector("[data-qty-minus]").addEventListener("click", function () {
      input.value = clamp((parseInt(input.value, 10) || 1) - 1);
    });
    qty.querySelector("[data-qty-plus]").addEventListener("click", function () {
      input.value = clamp((parseInt(input.value, 10) || 1) + 1);
    });
    input.addEventListener("change", function () { input.value = clamp(parseInt(input.value, 10)); });
  }
})();
