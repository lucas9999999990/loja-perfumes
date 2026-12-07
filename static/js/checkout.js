/* Checkout: busca as opções de frete do endereço escolhido e atualiza o resumo. */
(function () {
  "use strict";
  var form = document.getElementById("checkout-form");
  if (!form) return;
  var box = document.getElementById("shipping-options");
  var submit = document.getElementById("checkout-submit");
  var elShip = document.getElementById("summary-shipping");
  var elTotal = document.getElementById("summary-total");
  var subtotal = parseFloat(form.getAttribute("data-subtotal")) || 0;
  var fmt = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  var request = 0;

  function text(tag, content, cls) {
    var el = document.createElement(tag);
    el.textContent = content;
    if (cls) el.className = cls;
    return el;
  }

  function summary(price) {
    if (price === null) {
      elShip.textContent = "escolha a entrega";
      elShip.className = "muted";
      elTotal.textContent = fmt.format(subtotal);
      submit.disabled = true;
      return;
    }
    elShip.textContent = fmt.format(price);
    elShip.className = "";
    elTotal.textContent = fmt.format(subtotal + price);
    submit.disabled = false;
  }

  function render(data) {
    box.textContent = "";
    if (!data.options || !data.options.length) {
      box.appendChild(text("p", data.error || "Nenhuma opção de entrega para este CEP.", "stock stock--out"));
      summary(null);
      return;
    }
    data.options.forEach(function (o, i) {
      var label = document.createElement("label");
      label.className = "choice";
      var input = document.createElement("input");
      input.type = "radio";
      input.name = "shipping_service";
      input.value = o.id;
      input.required = true;
      input.setAttribute("data-price", o.price);
      input.checked = i === 0;
      var info = document.createElement("span");
      info.appendChild(document.createTextNode(o.label));
      info.appendChild(text("small", "Entrega em até " + o.days + " dias úteis após a confirmação do pagamento"));
      label.appendChild(input);
      label.appendChild(info);
      label.appendChild(text("span", fmt.format(parseFloat(o.price)), "choice__price"));
      box.appendChild(label);
    });
    var checked = box.querySelector("input:checked");
    summary(checked ? parseFloat(checked.getAttribute("data-price")) : null);
  }

  function load() {
    var addr = form.querySelector("input[name=address]:checked");
    if (!addr) return;
    var id = ++request;
    box.textContent = "";
    box.appendChild(text("p", "Calculando frete…", "muted"));
    summary(null);
    fetch(form.getAttribute("data-shipping-url") + "?address=" + encodeURIComponent(addr.value), {
      credentials: "same-origin",
    })
      .then(function (r) { return r.json(); })
      .then(function (data) { if (id === request) render(data); })
      .catch(function () {
        if (id !== request) return;
        box.textContent = "";
        box.appendChild(text("p", "Não foi possível calcular o frete. Tente novamente.", "stock stock--out"));
      });
  }

  form.addEventListener("change", function (e) {
    if (e.target.name === "address") load();
    if (e.target.name === "shipping_service") summary(parseFloat(e.target.getAttribute("data-price")));
  });
  load();
})();
