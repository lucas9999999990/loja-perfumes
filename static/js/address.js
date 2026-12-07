/* Preenche rua, bairro, cidade e UF pelo CEP (ViaCEP). Se falhar, o cliente digita normalmente. */
(function () {
  "use strict";
  var form = document.querySelector("[data-address-form]");
  if (!form) return;
  var zip = form.querySelector("[name=zip_code]");
  if (!zip) return;

  function set(name, value) {
    var el = form.querySelector("[name=" + name + "]");
    if (el && value) el.value = value;
  }

  function lookup() {
    var digits = zip.value.replace(/\D/g, "");
    if (digits.length !== 8) return;
    fetch("https://viacep.com.br/ws/" + digits + "/json/")
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.erro) return;
        set("street", d.logradouro);
        set("neighborhood", d.bairro);
        set("city", d.localidade);
        set("state", d.uf);
        var number = form.querySelector("[name=number]");
        if (number) number.focus();
      })
      .catch(function () {});
  }
  zip.addEventListener("blur", lookup);
  zip.addEventListener("input", function () { if (zip.value.replace(/\D/g, "").length === 8) lookup(); });
})();
