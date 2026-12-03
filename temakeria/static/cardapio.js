(() => {
  const search = document.querySelector('#busca');
  if (!search) return;

  const links = [...document.querySelectorAll('[data-category]')];
  const sections = [...document.querySelectorAll('[data-section]')];
  const status = document.querySelector('#search-status');
  const empty = document.querySelector('#sem-resultados');
  const normalize = text => text.toLocaleLowerCase('pt-BR').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  let category = '';

  function update() {
    const query = normalize(search.value.trim());
    let total = 0;
    for (const section of sections) {
      const selected = !category || section.dataset.section === category;
      const categoryName = section.querySelector('h2').textContent;
      let matches = 0;
      for (const dish of section.querySelectorAll('.dish')) {
        const content = normalize(categoryName + ' ' + dish.textContent);
        dish.hidden = !selected || !content.includes(query);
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
  document.querySelector('#limpar-busca').addEventListener('click', () => {
    search.value = '';
    category = '';
    update();
    search.focus();
  });
})();
