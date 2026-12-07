(() => {
  const search = document.getElementById('busca');
  if (!search) return;

  const links = [...document.querySelectorAll('[data-category]')];
  const normalize = text => text.toLocaleLowerCase('pt-BR').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const sections = [...document.querySelectorAll('[data-section]')].map(section => {
    const heading = section.querySelector('h2').textContent;
    const dishes = [...section.querySelectorAll('.dish')].map(dish => ({
      dish,
      content: normalize([heading, ...[...dish.querySelectorAll('h3, p, .dish-options')].map(node => node.textContent)].join(' ')),
    }));
    return {section, dishes};
  });
  const status = document.getElementById('search-status');
  const empty = document.getElementById('sem-resultados');
  let category = '';

  function update() {
    const terms = normalize(search.value.trim()).split(/\s+/);
    let total = 0;
    for (const {section, dishes} of sections) {
      const selected = !category || section.dataset.section === category;
      let matches = 0;
      for (const {dish, content} of dishes) {
        dish.hidden = !selected || !terms.every(term => content.includes(term));
        if (!dish.hidden) matches++;
      }
      section.hidden = matches === 0;
      total += matches;
    }
    for (const link of links) {
      if (link.dataset.category === category) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
    empty.hidden = total > 0;
    status.textContent = total === 1 ? '1 prato encontrado.' : total + ' pratos encontrados.';
  }

  function reset() {
    search.value = '';
    category = '';
    update();
  }

  for (const link of links) {
    link.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      category = link.dataset.category;
      update();
    });
  }
  search.closest('label').hidden = false;
  search.addEventListener('input', update);
  document.getElementById('limpar-busca').addEventListener('click', () => {
    reset();
    search.focus();
  });
  document.querySelector('[data-featured]')?.addEventListener('click', reset);
})()
