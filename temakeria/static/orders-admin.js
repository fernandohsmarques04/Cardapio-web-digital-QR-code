"use strict";

const byId = id => document.getElementById(id);
const brl = cents => (cents / 100).toLocaleString("pt-BR", {style: "currency", currency: "BRL"});
document.addEventListener("submit", event => {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
});

for (const button of document.querySelectorAll("[data-print]")) {
  button.addEventListener("click", () => {
    const seat = button.closest(".seat");
    seat?.classList.add("chosen");
    window.print();
    seat?.classList.remove("chosen");
  });
}

const list = byId("order-list");
if (list) {
  let audio;
  let muted = true;
  const sound = byId("sound");
  const monitor = byId("monitor");
  function chime() {
    if (muted) return;
    const gain = audio.createGain();
    const tone = audio.createOscillator();
    tone.frequency.value = 740;
    tone.frequency.setValueAtTime(988, audio.currentTime + 0.14);
    gain.gain.value = 0.1;
    gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.6);
    tone.connect(gain).connect(audio.destination);
    tone.start();
    tone.stop(audio.currentTime + 0.6);
  }
  sound.addEventListener("click", async () => {
    try {
      audio ||= new AudioContext();
      await audio.resume();
      muted = !muted;
      sound.textContent = muted ? "Ativar som" : "Silenciar";
      sound.setAttribute("aria-pressed", String(!muted));
      chime();
    } catch {
      monitor.textContent = "Som indisponível neste navegador.";
    }
  });
  let latest = Number(list.dataset.latest);
  async function refresh() {
    try {
      const response = await fetch(location.href, {cache: "no-store"});
      if (!response.ok || response.redirected) throw new Error();
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const updates = page.getElementById("order-list");
      const number = Number(updates.dataset.latest);
      if (number > latest) chime();
      latest = number;
      if (list.contains(document.activeElement) || list.querySelector("details[open]")) {
        monitor.textContent = number > Number(list.dataset.latest)
          ? "Novo pedido recebido. Termine a ação para atualizar." : "Atualização pausada durante a edição.";
      } else {
        list.replaceChildren(...updates.childNodes);
        list.dataset.latest = number;
        monitor.textContent = "Atualizado às " + new Date().toLocaleTimeString("pt-BR");
      }
    } catch {
      monitor.textContent = "Lista desatualizada. Confira a conexão e o acesso ao painel.";
    } finally {
      window.setTimeout(refresh, 8000);
    }
  }
  window.setTimeout(refresh, 8000);
}

const form = byId("manual-order");
if (form) {
  const cart = [];
  const product = () => JSON.parse(byId("product").selectedOptions[0].dataset.product);
  const options = byId("options");
  const note = byId("item-note");
  const quantity = byId("quantity");
  function updateChoices() {
    const item = product();
    options.replaceChildren();
    for (const [name,[low,high]] of Object.entries(item.rules)) {
      const rule = document.createElement("p");
      rule.textContent = name + " · escolha de " + low + " a " + high;
      options.append(rule);
    }
    item.choices.forEach((choice, index) => {
      const label = document.createElement("label");
      label.className = "check";
      const input = document.createElement("input");
      input.type = item.variants ? "radio" : "checkbox";
      input.name = "choice";
      input.value = choice.index;
      input.checked = item.variants && index === 0;
      label.append(input, choice.grupo + " · " + choice.nome + " · " + brl(choice.cents));
      options.append(label);
    });
  }
  function renderCart() {
    const lines = byId("cart-lines");
    lines.replaceChildren();
    cart.forEach(({label, line}, index) => {
      const row = document.createElement("div");
      row.className = "section-head";
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "button secondary";
      remove.textContent = "Remover";
      remove.addEventListener("click", () => { cart.splice(index, 1); renderCart(); });
      row.append(label + " · " + brl(line.quantity * line.price), remove);
      lines.append(row);
    });
    form.elements.items.value = JSON.stringify(cart.map(entry => entry.line));
    byId("send-order").disabled = !cart.length;
    byId("add-item").disabled = cart.length >= 30;
    byId("send-order").textContent = "Enviar pedido · " + brl(cart.reduce(
      (total, {line}) => total + line.price * line.quantity, 0));
  }
  byId("product").addEventListener("change", updateChoices);
  updateChoices();
  byId("add-item").addEventListener("click", () => {
    if (!quantity.value || !quantity.reportValidity()) { quantity.focus(); return; }
    const item = product();
    const choices = Array.from(options.querySelectorAll(":checked"), field => Number(field.value));
    const selected = item.choices.filter(choice => choices.includes(choice.index));
    for (const [name,[low,high]] of Object.entries(item.rules)) {
      const count = selected.filter(option => option.grupo === name).length;
      if (count < low || count > high) {
        window.alert(name + " · escolha de " + low + " a " + high);
        return;
      }
    }
    const price = selected.reduce((sum, choice) => sum + choice.cents, item.variants ? 0 : item.price_cents);
    const label = [quantity.value + " × " + item.name, ...selected.map(c => c.nome), note.value].filter(Boolean).join(" · ");
    cart.push({label, line: {product: item.id, quantity: Number(quantity.value), choices, price, notes: note.value}});
    note.value = "";
    quantity.value = 1;
    updateChoices();
    renderCart();
  });
}

const payment = byId("settle");
if (payment && byId("balance")) {
  function cents(field) {
    const parts = (field?.value.trim() || "0").match(/^([0-9]{1,12})(?:[,.]([0-9]{1,2}))?$/);
    return parts ? Number(parts[1]) * 100 + Number((parts[2] || "").padEnd(2, "0")) : NaN;
  }
  function balance() {
    const discount = cents(payment.elements.discount);
    const total = Number(payment.elements.subtotal.value) - discount;
    const paid = Array.from(payment.querySelectorAll("[data-payment]")).reduce((sum, field) => sum + cents(field), 0);
    const pending = total - paid;
    byId("balance").textContent = Number.isNaN(pending) || total < 0 ? "Confira os valores."
      : "Total " + brl(total) + " · " + (pending < 0 ? "Excedente " : "Falta ") + brl(Math.abs(pending));
  }
  payment.addEventListener("input", balance);
  balance();
}
