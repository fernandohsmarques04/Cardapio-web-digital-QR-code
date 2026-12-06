const checkout = document.getElementById("submit-order");
if (checkout) {
  const basket = [];
  const list = document.getElementById("order-items");
  const total = document.getElementById("order-total");
  const message = document.getElementById("order-message");
  const send = checkout.querySelector("button");
  const money = new Intl.NumberFormat("pt-BR", {style: "currency", currency: "BRL"});
  const storageKey = `temakeria-order:${checkout.dataset.url}`;
  let pending = null;
  try {
    pending = JSON.parse(sessionStorage.getItem(storageKey));
  } catch {
    // The page can still send a new order if browser storage is unavailable.
  }

  function drawBasket() {
    const rows = basket.map((item, index) => {
      const row = document.createElement("li");
      row.textContent = `${item.quantity} × ${item.label} · ${money.format(item.quantity * item.price / 100)}`;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.disabled = Boolean(pending);
      remove.textContent = "Remover";
      remove.addEventListener("click", () => {
        basket.splice(index, 1);
        drawBasket();
      });
      row.append(remove);
      return row;
    });
    list.replaceChildren(...rows);
    const cents = basket.reduce((sum, item) => sum + item.quantity * item.price, 0);
    total.textContent = `Total · ${money.format(cents / 100)}`;
    send.disabled = !basket.length;
  }

  function clearPending() {
    pending = null;
    try {
      sessionStorage.removeItem(storageKey);
    } catch {
      // The in-memory record has already been cleared.
    }
  }

  if (pending) {
    basket.push(...pending.items);
    checkout.elements.notes.value = pending.notes;
    drawBasket();
    message.textContent = "Confira se o pedido anterior foi recebido usando Enviar pedido novamente.";
  }

  for (const form of document.querySelectorAll(".order-product")) {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (pending) {
        message.textContent = "Confirme o pedido anterior antes de alterar os itens.";
        return;
      }
      if (basket.length >= 30) {
        message.textContent = "O pedido comporta até 30 linhas.";
        return;
      }
      const choiceError = form.querySelector(".choice-error");
      choiceError.hidden = true;
      for (const group of form.querySelectorAll("fieldset[data-minimum]")) {
        const selected = group.querySelectorAll("input:checked").length;
        const {minimum, maximum} = group.dataset;
        if (selected < Number(minimum) || selected > Number(maximum)) {
          choiceError.textContent = `${group.querySelector("legend").textContent} Selecione de ${minimum} a ${maximum} opções.`;
          choiceError.hidden = false;
          group.querySelector("input").focus();
          return;
        }
      }
      const choices = [...form.querySelectorAll('input[name="choice"]:checked, select[name="choice"] option:checked')];
      const price = Number(form.dataset.price) + choices.reduce((sum, option) => sum + Number(option.dataset.cents), 0);
      basket.push({
        product: Number(form.dataset.product),
        quantity: Number(form.elements.quantity.value),
        choices: choices.map(option => Number(option.value)),
        price,
        label: [form.querySelector("h2").textContent, ...choices.map(option => option.textContent || option.parentElement.textContent)].join(" · "),
      });
      message.textContent = "Item adicionado ao pedido.";
      drawBasket();
    });
  }

  checkout.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!basket.length || send.disabled) return;
    send.disabled = true;
    for (const remove of list.querySelectorAll("button")) remove.disabled = true;
    if (!pending) {
      pending = {key: checkout.dataset.key, notes: checkout.elements.notes.value, items: basket.slice()};
      try {
        sessionStorage.setItem(storageKey, JSON.stringify(pending));
      } catch {
        // Keep the request key in memory for retries on this page.
      }
    }
    try {
      const response = await fetch(checkout.dataset.url, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-Order-Token": checkout.dataset.csrf},
        body: JSON.stringify(pending),
      });
      if (response.status === 409) {
        const data = await response.json();
        clearPending();
        drawBasket();
        message.textContent = data.error;
        return;
      }
      if (!response.ok) throw new Error();
      const data = await response.json();
      clearPending();
      message.textContent = `Pedido ${data.number} recebido.`;
      checkout.hidden = true;
      for (const form of document.querySelectorAll(".order-product")) form.hidden = true;
    } catch {
      message.textContent = "O envio ficou sem confirmação. Use Enviar pedido novamente para verificar.";
      send.disabled = false;
    }
  });
}
