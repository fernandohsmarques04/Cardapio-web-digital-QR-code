(() => {
  const byId = id => document.getElementById(id);
  const service = byId('table-service');
  if (!service) return;

  const checkout = byId('submit-order');
  const send = checkout.querySelector('button');
  const customize = byId('customize-dish');
  const activation = byId('activate-table');
  const dishDialog = byId('dish-dialog');
  const cartDialog = byId('cart-dialog');
  const activationDialog = byId('activation-dialog');
  const accountDialog = byId('account-dialog');
  const orderMessage = byId('order-message');
  const accountMessage = byId('account-message');
  const list = byId('order-items');
  const confirmation = byId('cart-confirmation');
  const storageKey = 'temakeria-cart:v1:' + checkout.dataset.url;
  const formatter = new Intl.NumberFormat('pt-BR', {style: 'currency', currency: 'BRL'});
  const money = cents => formatter.format(cents / 100);
  const catalog = new Map([...document.querySelectorAll('.product-template')].map(template => {
    const options = [...template.content.querySelectorAll('[data-cents]')].map(option => ({
      index: Number(option.value), label: option.dataset.label, cents: Number(option.dataset.cents),
    }));
    return [Number(template.dataset.product), {
      name: template.closest('.dish').querySelector('h3').textContent.trim(),
      base: Number(template.dataset.base),
      variants: Boolean(template.content.querySelector('select')),
      options: new Map(options.map(option => [option.index, option])),
      template,
    }];
  }));

  let {basket, pending} = readCart();
  let sessionId = Number(service.dataset.session) || null;
  let productId;
  let sending = false;
  let fetchingAccount = false;
  let returnToCart = false;
  let feedbackTimer;
  let refreshTimer;
  let firstKey = checkout.dataset.key;

  function readCart() {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey));
      if (saved && Array.isArray(saved.basket)) {
        const validBasket = saved.basket.filter(item => item &&
          Number.isSafeInteger(item.product) && Number.isSafeInteger(item.price) &&
          Number.isInteger(item.quantity) && item.quantity >= 1 && item.quantity <= 30 &&
          Array.isArray(item.choices) && item.choices.every(Number.isInteger) &&
          Array.isArray(item.labels) && item.labels.every(label => typeof label === 'string') &&
          typeof item.name === 'string' && typeof item.notes === 'string').slice(0, 30);
        const resume = saved.pending;
        const validPending = resume && /^[A-Za-z0-9_-]{32}$/.test(resume.key) &&
          Number.isSafeInteger(resume.session_id) && Array.isArray(resume.items);
        return {basket: validBasket, pending: validPending ? resume : null};
      }
    } catch {
      // Volatile storage still supports checkout in this page.
    }
    return {basket: [], pending: null};
  }

  function saveCart() {
    try {
      if (basket.length || pending) localStorage.setItem(storageKey, JSON.stringify({basket, pending}));
      else localStorage.removeItem(storageKey);
    } catch {
      // Stale or disabled browser storage cannot prevent checkout.
    }
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function message(target, text, tone = '') {
    target.textContent = text;
    target.dataset.tone = tone;
  }

  function notify(text) {
    const feedback = byId('cart-feedback');
    clearTimeout(feedbackTimer);
    feedback.textContent = text;
    feedbackTimer = setTimeout(() => { feedback.textContent = ''; }, 2800);
  }

  function assess(item) {
    const product = catalog.get(item.product);
    if (!product || (product.variants && item.choices.length !== 1)) return {valid: false};
    const options = item.choices.map(index => product.options.get(index));
    if (options.some((option, index) => !option || option.label !== item.labels[index])) return {valid: false};
    const price = options.reduce((cents, option) => cents + option.cents, product.base);
    return {valid: true, price};
  }

  function rowButton(text, label, action, className, disabled, callback) {
    const button = element('button', text, className);
    button.type = 'button';
    button.dataset.action = action;
    button.disabled = disabled;
    button.setAttribute('aria-label', label);
    button.addEventListener('click', callback);
    return button;
  }

  function editBasket(index, action, change) {
    change();
    saveCart();
    renderBasket();
    const row = list.children[Math.min(index, list.children.length - 1)];
    const target = row?.querySelector('[data-action="' + action + '"]:enabled') || row?.querySelector('button:enabled');
    (target || cartDialog.querySelector('[data-close]')).focus();
  }

  function drawLine(item, index, current, locked) {
    const name = catalog.get(item.product)?.name || item.name;
    const row = element('li', undefined, 'cart-item');
    const line = element('div', undefined, 'cart-line');
    line.append(element('strong', name), element('strong', money(item.price * item.quantity)));
    row.append(line);
    if (item.labels.length) row.append(element('p', item.labels.join(' · '), 'cart-choices'));

    const controls = element('div', undefined, 'cart-controls');
    const less = rowButton('−', 'Diminuir quantidade de ' + name, 'less', 'quantity-button', locked || item.quantity === 1,
      () => editBasket(index, 'less', () => { item.quantity--; }));
    const more = rowButton('+', 'Aumentar quantidade de ' + name, 'more', 'quantity-button', locked || item.quantity === 30,
      () => editBasket(index, 'more', () => { item.quantity++; }));
    const remove = rowButton('Remover', 'Remover ' + name, 'remove', 'remove-item', locked,
      () => editBasket(index, 'remove', () => { basket.splice(index, 1); }));
    controls.append(less, element('span', String(item.quantity)), more, remove);
    row.append(controls);

    const note = element('label', 'Observação', 'order-field');
    const input = document.createElement('textarea');
    input.rows = 1;
    input.maxLength = 200;
    input.value = item.notes;
    input.readOnly = locked;
    input.setAttribute('aria-label', 'Observação para ' + name);
    input.addEventListener('input', () => {
      item.notes = input.value;
      saveCart();
    });
    note.append(input);
    row.append(note);
    if (!locked && !current.valid) {
      row.append(element('p', 'Este prato ou uma das opções ficou indisponível. Remova o item para enviar.', 'cart-invalid'));
    } else if (!locked && current.price !== item.price) {
      row.append(element('p', 'Preço atualizado para ' + money(current.price) + ' por unidade.', 'cart-invalid'));
      row.append(rowButton('Aceitar novo preço', 'Aceitar novo preço de ' + name, 'price', 'order-secondary', false,
        () => editBasket(index, 'price', () => { item.price = current.price; })));
    }
    return row;
  }

  function renderControls(canSend) {
    const hasItems = basket.length > 0;
    byId('open-activation').hidden = Boolean(sessionId);
    byId('open-account').hidden = !sessionId;
    byId('cart-activation').hidden = !hasItems || Boolean(sessionId) || Boolean(pending?.expired);
    byId('review-order').hidden = !pending?.expired;
    checkout.hidden = !hasItems || !sessionId || Boolean(pending?.expired);
    send.disabled = sending || !hasItems || (!pending && !canSend);
    send.textContent = sending ? 'Enviando…' : pending ? 'Tentar envio novamente' : 'Enviar pedido';
    checkout.setAttribute('aria-busy', String(sending));
  }

  function renderBasket() {
    const assessed = basket.map(assess);
    const locked = sending || Boolean(pending);
    list.replaceChildren(...basket.map((item, index) => drawLine(item, index, assessed[index], locked)));
    const cents = basket.reduce((sum, item) => sum + item.quantity * item.price, 0);
    byId('empty-cart').hidden = basket.length > 0 || !confirmation.hidden;
    byId('order-summary').hidden = !basket.length;
    byId('order-subtotal').textContent = money(cents);
    byId('order-total').textContent = money(cents);
    byId('cart-subtotal').textContent = money(cents);
    byId('cart-count').textContent = basket.reduce((sum, item) => sum + item.quantity, 0);
    renderControls(assessed.every((item, index) => item.valid && item.price === basket[index].price));
  }

  function selectedOptions() {
    return [...customize.querySelectorAll('input[name="choice"]:checked, option[data-cents]:checked')].map(option => ({
      index: Number(option.value), label: option.dataset.label, cents: Number(option.dataset.cents),
    }));
  }

  function unitPrice(product, options) {
    return options.reduce((sum, option) => sum + option.cents, product.base);
  }

  function updateDishTotal() {
    const product = catalog.get(productId);
    const options = selectedOptions();
    const quantity = customize.elements.quantity.valueAsNumber;
    for (const group of customize.querySelectorAll('.option-group')) {
      const count = group.querySelectorAll(':checked').length;
      const validGroup = count >= Number(group.dataset.min) && count <= Number(group.dataset.max);
      group.querySelector('input').setCustomValidity(validGroup ? '' : group.querySelector('legend').textContent);
    }
    const valid = (!product.variants || options.length === 1) && Number.isInteger(quantity) && quantity >= 1 && quantity <= 30;
    byId('dish-subtotal').textContent = valid ? money(unitPrice(product, options) * quantity) : '';
  }

  for (const button of document.querySelectorAll('[data-choose]')) {
    button.hidden = false;
    button.addEventListener('click', () => {
      if (pending) {
        cartDialog.showModal();
        return;
      }
      productId = Number(button.dataset.choose);
      const product = catalog.get(productId);
      customize.reset();
      byId('dish-dialog-title').textContent = product.name;
      byId('dish-choices').replaceChildren(product.template.content.cloneNode(true));
      updateDishTotal();
      dishDialog.showModal();
    });
  }

  customize.addEventListener('input', updateDishTotal);
  customize.addEventListener('submit', event => {
    event.preventDefault();
    if (pending || basket.length >= 30) {
      dishDialog.close();
      cartDialog.showModal();
      if (!pending) message(orderMessage, 'O pedido comporta até 30 itens diferentes.', 'error');
      return;
    }

    const product = catalog.get(productId);
    const options = selectedOptions();
    const quantity = customize.elements.quantity.valueAsNumber;
    basket.push({
      product: productId,
      name: product.name,
      quantity,
      choices: options.map(option => option.index),
      labels: options.map(option => option.label),
      price: unitPrice(product, options),
      notes: customize.elements.notes.value,
    });
    saveCart();
    confirmation.hidden = true;
    message(orderMessage, '');
    renderBasket();
    dishDialog.close();
    notify(product.name + ' adicionado ao carrinho.');
  });

  function markExpired() {
    if (!pending || pending.expired) return;
    pending.expired = true;
    saveCart();
    message(orderMessage, 'O atendimento anterior foi encerrado. Confirme com a equipe se o pedido anterior foi recebido antes de reenviar os itens.', 'error');
  }

  function setSession(id, isOpen) {
    sessionId = id || null;
    if (isOpen === false || (sessionId && pending?.session_id !== sessionId)) markExpired();
    const text = sessionId ? 'Atendimento vinculado a este celular.' :
      isOpen === false ? 'A equipe precisa abrir o atendimento desta mesa.' :
      'Peça o código à equipe para enviar pedidos e consultar a conta.';
    message(byId('table-message'), text);
    renderBasket();
  }

  async function request(url, body) {
    const options = body ? {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Order-Token': checkout.dataset.csrf},
      body: JSON.stringify(body),
    } : {cache: 'no-store'};
    const response = await fetch(url, {...options, signal: AbortSignal.timeout(12000)});
    const json = response.headers.get('Content-Type')?.includes('application/json');
    return {response, data: json ? await response.json() : {}};
  }

  function openActivation(fromCart) {
    returnToCart = fromCart;
    if (fromCart) cartDialog.close();
    activation.reset();
    message(byId('activation-message'), '');
    activationDialog.showModal();
  }

  const activateButton = activation.querySelector('button');
  activation.addEventListener('submit', async event => {
    event.preventDefault();
    if (activateButton.disabled) return;
    activateButton.disabled = true;
    activateButton.textContent = 'Vinculando…';
    const feedback = byId('activation-message');
    message(feedback, '');
    try {
      const {response, data} = await request(service.dataset.activate, {code: activation.elements.code.value});
      if (!response.ok || !Number.isSafeInteger(data.session_id)) {
        const fallback = response.status === 429 ? 'Muitas tentativas. Aguarde e tente novamente.' : 'Não foi possível vincular a mesa. Confira o código e tente novamente.';
        message(feedback, data.error || fallback, 'error');
        return;
      }
      setSession(data.session_id, true);
      const showCart = activationDialog.open && returnToCart;
      activationDialog.close();
      if (showCart) cartDialog.showModal();
      else if (!cartDialog.open && !accountDialog.open) byId('open-account').focus();
    } catch {
      message(feedback, 'Não foi possível confirmar o vínculo. Tente novamente.', 'error');
    } finally {
      activateButton.disabled = false;
      activateButton.textContent = 'Vincular mesa';
    }
  });

  function nextKey() {
    if (firstKey) {
      const key = firstKey;
      firstKey = '';
      return key;
    }
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
  }

  checkout.addEventListener('submit', async event => {
    event.preventDefault();
    if (send.disabled || sending || !basket.length || !sessionId || pending?.expired) return;
    if (!pending) {
      const items = basket.map(({product, quantity, choices, price, notes}) => ({product, quantity, choices, price, notes}));
      pending = {key: nextKey(), session_id: sessionId, items};
      saveCart();
    }

    sending = true;
    message(orderMessage, '');
    renderBasket();
    try {
      const {response, data} = await request(checkout.dataset.url, pending);
      if (response.status === 409 && data.expired) {
        markExpired();
        setSession(null, data.open);
      } else if (response.status === 409 && data.error) {
        pending = null;
        saveCart();
        message(orderMessage, data.error, 'error');
      } else if (response.ok && Number.isSafeInteger(data.number)) {
        basket = [];
        pending = null;
        saveCart();
        confirmation.hidden = false;
        message(orderMessage, 'Pedido nº ' + data.number + ' recebido.', 'success');
        if (cartDialog.open) byId('confirmed-account').focus();
        else notify('Pedido nº ' + data.number + ' recebido.');
      } else {
        throw new Error('Resposta sem confirmação');
      }
    } catch {
      message(orderMessage, 'O envio ficou sem confirmação. Tente novamente para verificar o mesmo pedido.', 'error');
    } finally {
      sending = false;
      renderBasket();
    }
  });

  byId('review-order').addEventListener('click', () => {
    pending = null;
    saveCart();
    message(orderMessage, 'Confira os itens antes de fazer um novo pedido.', 'error');
    renderBasket();
    (list.querySelector('button:enabled') || cartDialog.querySelector('[data-close]')).focus();
  });

  function drawOrder(order) {
    const row = element('li', undefined, 'account-order');
    const heading = element('div', undefined, 'account-order-header');
    heading.toggleAttribute('data-canceled', order.status === 'Cancelado');
    heading.append(element('strong', 'Pedido nº ' + order.number + ' · ' + money(order.total_cents)),
      element('strong', order.status));
    row.append(heading);
    const items = element('ul');
    for (const item of order.items) {
      const details = [item.options?.join(' / '), item.notes].filter(Boolean).join(' · ');
      items.append(element('li', item.quantity + ' × ' + item.name + (details ? ' · ' + details : '')));
    }
    row.append(items);
    if (order.notes) row.append(element('p', order.notes));
    return row;
  }

  async function refreshAccount(showLoading = false) {
    if (fetchingAccount || !accountDialog.open || document.hidden) return;
    fetchingAccount = true;
    const refresh = byId('refresh-account');
    refresh.disabled = true;
    if (showLoading) message(accountMessage, 'Atualizando conta…');
    try {
      const {response, data} = await request(service.dataset.account);
      if (!response.ok) throw new Error('Conta indisponível');
      const authorized = data.authorized && Number.isSafeInteger(data.session_id);
      if (!authorized) {
        setSession(null, data.open);
        byId('account-summary').hidden = true;
        byId('account-orders').replaceChildren();
        message(accountMessage, data.open ? 'Vincule este celular ao atendimento para consultar a conta.' :
          'O atendimento desta mesa foi encerrado.', 'error');
        return;
      }
      byId('account-total').textContent = money(data.total_cents);
      byId('account-summary').hidden = false;
      byId('account-orders').replaceChildren(...data.orders.map(drawOrder));
      message(accountMessage, data.orders.length ? '' : 'Nenhum pedido foi enviado neste atendimento.');
    } catch {
      message(accountMessage, 'Não foi possível atualizar a conta. Tente novamente.', 'error');
    } finally {
      fetchingAccount = false;
      refresh.disabled = false;
    }
  }

  function openAccount() {
    if (cartDialog.open) cartDialog.close();
    accountDialog.showModal();
    refreshAccount(true);
    refreshTimer = setInterval(() => refreshAccount(), 10000);
  }

  accountDialog.addEventListener('close', () => {
    clearInterval(refreshTimer);
    byId('account-summary').hidden = true;
    byId('account-orders').replaceChildren();
    message(accountMessage, '');
  });
  byId('refresh-account').addEventListener('click', () => refreshAccount(true));
  byId('open-account').addEventListener('click', openAccount);
  byId('confirmed-account').addEventListener('click', openAccount);
  byId('open-activation').addEventListener('click', () => openActivation(false));
  byId('cart-activation').addEventListener('click', () => openActivation(true));
  byId('open-cart').addEventListener('click', () => cartDialog.showModal());
  for (const button of document.querySelectorAll('[data-close]')) {
    button.addEventListener('click', () => button.closest('dialog').close());
  }

  if (pending?.expired) {
    message(orderMessage, 'O atendimento anterior foi encerrado. Confirme com a equipe se o pedido anterior foi recebido antes de reenviar os itens.', 'error');
  } else if (pending) {
    message(orderMessage, 'Há um pedido sem confirmação. Tente o envio novamente para verificar se ele foi recebido.');
    if (sessionId && pending.session_id !== sessionId) markExpired();
  }
  renderBasket();
  byId('open-cart').parentElement.hidden = false;
})()
