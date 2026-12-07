/* Página de pagamento: copiar código, acompanhar confirmação e Card Payment Brick. */
(function () {
  "use strict";
  var node = document.getElementById("pay-config");
  if (!node) return;
  var cfg = JSON.parse(node.textContent);

  // ---- Copiar código Pix / código de barras ----
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var src = document.querySelector(btn.getAttribute("data-copy"));
      if (!src) return;
      src.select();
      var done = function () {
        var old = btn.textContent;
        btn.textContent = "Copiado!";
        setTimeout(function () { btn.textContent = old; }, 2000);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(src.value).then(done, function () { document.execCommand("copy"); done(); });
      } else {
        document.execCommand("copy");
        done();
      }
    });
  });

  // ---- Acompanhar a confirmação (Pix e boleto) ----
  if (document.getElementById("pay-wait")) {
    var tries = 0;
    var poll = function () {
      tries += 1;
      fetch(cfg.statusUrl, { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (d.status !== "pending_payment") { window.location = cfg.detailUrl; return; }
          if (tries < 360) setTimeout(poll, 5000);
        })
        .catch(function () { if (tries < 360) setTimeout(poll, 10000); });
    };
    setTimeout(poll, 5000);
  }

  // ---- Cartão (Card Payment Brick do Mercado Pago) ----
  var container = document.getElementById("card-brick");
  if (!container || !window.MercadoPago || !cfg.publicKey) return;
  var errorBox = document.getElementById("card-error");
  var mp = new window.MercadoPago(cfg.publicKey, { locale: "pt-BR" });

  mp.bricks().create("cardPayment", "card-brick", {
    initialization: { amount: Number(cfg.amount), payer: { email: cfg.email } },
    customization: { visual: { style: { theme: "default" } } },
    callbacks: {
      onReady: function () {},
      onSubmit: function (formData) {
        errorBox.hidden = true;
        return new Promise(function (resolve, reject) {
          fetch(cfg.payUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", "X-CSRFToken": cfg.csrf },
            body: JSON.stringify(formData),
          })
            .then(function (r) { return r.json(); })
            .then(function (d) {
              if (d.redirect) { resolve(); window.location = d.redirect; return; }
              errorBox.textContent = d.message || "Não foi possível concluir o pagamento.";
              errorBox.hidden = false;
              reject();
            })
            .catch(function () {
              errorBox.textContent = "Falha de conexão. Tente novamente.";
              errorBox.hidden = false;
              reject();
            });
        });
      },
      onError: function (error) { if (window.console) console.error(error); },
    },
  });
})();
