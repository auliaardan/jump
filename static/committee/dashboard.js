const activeLink = document.querySelector('.side [aria-current]');
if (activeLink) activeLink.scrollIntoView({block: 'nearest', inline: 'nearest'});

document.querySelectorAll('[data-open]').forEach(button => {
  button.addEventListener('click', () => document.getElementById(button.dataset.open).showModal());
});
document.querySelectorAll('[data-close]').forEach(button => {
  button.addEventListener('click', () => button.closest('dialog').close());
});

// Keep the full Django table available without JavaScript.
for (const panel of document.querySelectorAll('[data-table]')) {
  const table = panel.querySelector('table');
  const body = table.tBodies[0];
  const rows = Array.from(body.rows);
  const query = panel.querySelector('input[type=search]');
  const filters = Array.from(panel.querySelectorAll('select[data-key]'));
  const empty = panel.querySelector('.empty');
  const pager = panel.querySelector('.pager');
  const [previous, next] = pager.querySelectorAll('button');
  const size = pager.querySelector('select');
  let page = 0;

  function render() {
    const term = query.value.trim().toLocaleLowerCase();
    const matches = rows.filter(row =>
      filters.every(f => !f.value || row.dataset[f.dataset.key] === f.value) &&
      row.textContent.toLocaleLowerCase().includes(term));
    const start = page * Number(size.value);
    const end = Math.min(start + Number(size.value), matches.length);
    rows.forEach(row => row.hidden = true);
    matches.slice(start, end).forEach(row => row.hidden = false);
    empty.hidden = matches.length > 0;
    pager.hidden = matches.length <= 10 && size.value === '10';
    pager.querySelector('small').textContent = (start + 1) + '–' + end + ' of ' + matches.length;
    previous.disabled = !page;
    next.disabled = end >= matches.length;
  }
  function reset() {
    page = 0;
    render();
  }
  query.addEventListener('input', reset);
  for (const select of [...filters, size]) select.addEventListener('change', reset);
  previous.onclick = () => { page--; render(); };
  next.onclick = () => { page++; render(); };

  for (const th of table.tHead.rows[0].cells) {
    if (!th.textContent.trim() || th.hasAttribute('data-fixed')) continue;
    const button = document.createElement('button');
    button.className = 'sort';
    button.textContent = th.textContent;
    th.replaceChildren(button);
    button.onclick = () => {
      const asc = th.getAttribute('aria-sort') !== 'ascending';
      table.querySelectorAll('[aria-sort]').forEach(el => el.removeAttribute('aria-sort'));
      th.setAttribute('aria-sort', asc ? 'ascending' : 'descending');
      const key = row => {
        const cell = row.cells[th.cellIndex];
        return cell.dataset.sort || cell.textContent.trim();
      };
      rows.sort((a, b) => (asc ? 1 : -1) * key(a).localeCompare(key(b), undefined, {numeric: true}));
      body.append(...rows);
      reset();
    };
  }
  render();
}

const editor = document.querySelector('#editor');
if (editor) {
  editor.addEventListener('cancel', () => location.assign(location.pathname));
  editor.showModal();
  editor.querySelector('.errorlist')?.scrollIntoView({block: 'center'});
}

const addCategory = document.querySelector('#add-category');
if (addCategory) {
  const rows = document.querySelector('#category-rows');
  const total = document.querySelector('#id_categories-TOTAL_FORMS');
  const template = document.querySelector('#category-template');
  addCategory.onclick = () => {
    rows.insertAdjacentHTML('beforeend', template.innerHTML.replaceAll('__prefix__', total.value));
    total.value = rows.children.length;
    rows.lastElementChild.querySelector('input[type=text]').focus();
  };
  rows.onclick = event => {
    if (!event.target.matches('[data-discard]')) return;
    event.target.closest('.catrow').remove();
    Array.from(rows.children).forEach((row, index) => {
      for (const field of row.querySelectorAll('input')) {
        for (const key of ['name', 'id']) {
          field[key] = field[key].replace(/categories-\d+-/, 'categories-' + index + '-');
        }
      }
    });
    total.value = rows.children.length;
  };
}
