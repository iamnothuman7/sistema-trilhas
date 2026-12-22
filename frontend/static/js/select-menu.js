/**
 * Listas de seleção personalizadas (site e gestão).
 * O <select> original continua na página: valor, validação, envio e scripts não mudam.
 * Aqui só trocamos a lista do sistema operacional pela nossa. Também atende campos com <datalist>.
 * Para manter a lista nativa em um campo, use o atributo data-native.
 */
(() => {
  'use strict';
  if (window.morcegoSelectMenu) return;
  const doc = document;
  const SEARCH_FROM = 9;
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const isSheet = () => matchMedia('(max-width: 640px)').matches;
  const eligible = el => el instanceof HTMLSelectElement && !el.multiple && el.size < 2 && !el.hasAttribute('data-native');
  let open = null, serial = 0;

  function make(tag, className, text) {
    const el = doc.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function labelText(field) {
    if (field.getAttribute('aria-label')) return field.getAttribute('aria-label');
    const label = field.labels?.[0];
    if (!label) return 'Escolha uma opção';
    // Só o texto do próprio rótulo: alguns rótulos envolvem o campo e as opções.
    const copy = label.cloneNode(true);
    copy.querySelectorAll('select,input,textarea,small,svg,i').forEach(el => el.remove());
    return copy.textContent.replace(/[\s*:]+$/, '').replace(/\s+/g, ' ').trim() || 'Escolha uma opção';
  }

  function place() {
    if (!open || open.sheet) return;
    const {panel, field, list} = open;
    const box = field.getBoundingClientRect();
    if (!field.isConnected || box.bottom < 0 || box.top > innerHeight) { close(); return; }
    const below = innerHeight - box.bottom - 14, above = box.top - 14;
    list.style.maxHeight = '320px';
    const up = panel.offsetHeight > below && above > below;
    list.style.maxHeight = `${Math.max(120, Math.min(320, up ? above : below) - (open.search ? 62 : 0))}px`;
    panel.style.minWidth = `${box.width}px`;
    panel.style.left = panel.style.top = '0px';
    const base = panel.getBoundingClientRect(); // desconta um ancestral com transform (ex.: janela de diálogo)
    const left = Math.max(8, Math.min(box.left, innerWidth - base.width - 8));
    const top = up ? box.top - base.height - 6 : box.bottom + 6;
    panel.style.left = `${left - base.left}px`;
    panel.style.top = `${top - base.top}px`;
    panel.classList.toggle('is-up', up);
  }

  function setActive(item, scroll = true) {
    open.active?.classList.remove('is-active');
    open.active = item || null;
    const owner = open.search || (open.suggest ? open.field : open.list);
    if (!item) { owner.removeAttribute('aria-activedescendant'); return; }
    item.classList.add('is-active');
    owner.setAttribute('aria-activedescendant', item.id);
    if (scroll) {
      const {list} = open;
      const a = item.getBoundingClientRect(), b = list.getBoundingClientRect();
      if (a.top < b.top) list.scrollTop -= b.top - a.top + 6;
      else if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom + 6;
    }
  }

  const choices = () => open.items.filter(item => !item.el.hidden && !item.disabled);

  function move(step) {
    const available = choices();
    if (!available.length) return;
    const index = available.findIndex(item => item.el === open.active);
    const next = step === 'first' ? 0 : step === 'last' ? available.length - 1
      : index < 0 ? (step > 0 ? 0 : available.length - 1) : Math.max(0, Math.min(available.length - 1, index + step));
    setActive(available[next].el);
  }

  function filter(text) {
    const wanted = normalize(text);
    let visible = 0;
    for (const item of open.items) {
      item.el.hidden = Boolean(wanted) && !normalize(item.text).includes(wanted);
      if (!item.el.hidden) visible++;
    }
    open.list.querySelectorAll('.sm-group').forEach(group => { group.hidden = Boolean(wanted); });
    open.empty.hidden = visible > 0;
    return visible;
  }

  function close(focus = false) {
    if (!open) return;
    const {field, root, suggest} = open;
    open = null;
    root.remove();
    field.classList.remove('is-menu-open');
    field.removeAttribute(suggest ? 'aria-expanded' : 'data-menu-open');
    if (suggest) { field.removeAttribute('aria-controls'); field.removeAttribute('aria-activedescendant'); }
    doc.documentElement.classList.remove('sm-locked');
    // No toque, devolver o foco reabriria o seletor do aparelho.
    if (focus && field.isConnected && !matchMedia('(pointer: coarse)').matches) field.focus({preventScroll: true});
  }

  function choose(item) {
    const {field, suggest} = open;
    if (!item || item.disabled) return;
    const changed = suggest ? field.value !== item.value : field.selectedIndex !== item.index;
    close(true);
    if (!changed) return;
    if (suggest) field.value = item.value;
    else field.selectedIndex = item.index;
    for (const type of ['input', 'change']) field.dispatchEvent(new Event(type, {bubbles: true}));
  }

  function build(field, {suggest = false, entries}) {
    close();
    const id = `select-menu-${++serial}`;
    const sheet = !suggest && isSheet();
    const root = make('div', `sm-root${sheet ? ' is-sheet' : ''}`);
    const panel = make('div', 'sm-panel');
    const list = make('div', 'sm-list');
    list.id = id;
    list.setAttribute('role', 'listbox');
    list.tabIndex = -1;
    const title = suggest ? 'Sugestões' : labelText(field);
    list.setAttribute('aria-label', title);
    const empty = make('p', 'sm-empty', 'Nenhuma opção encontrada.');
    empty.hidden = true;
    open = {field, root, panel, list, empty, sheet, suggest, items: [], active: null, search: null};
    let group = null;
    for (const entry of entries) {
      if (entry.group && entry.group !== group) list.append(make('div', 'sm-group', entry.group));
      group = entry.group;
      const el = make('div', 'sm-option');
      el.id = `${id}-${open.items.length}`;
      el.setAttribute('role', 'option');
      el.setAttribute('aria-selected', String(entry.selected));
      if (entry.disabled) el.setAttribute('aria-disabled', 'true');
      if (entry.muted) el.classList.add('is-muted');
      el.append(make('span', 'sm-text', entry.text), make('span', 'sm-check'));
      list.append(el);
      open.items.push({...entry, el});
    }
    if (sheet) {
      panel.setAttribute('role', 'dialog');
      panel.setAttribute('aria-modal', 'true');
      panel.setAttribute('aria-label', title);
      const head = make('div', 'sm-head');
      const button = make('button', 'sm-close', 'Fechar');
      button.type = 'button';
      button.addEventListener('click', () => close());
      head.append(make('strong', '', title), button);
      panel.append(head);
      doc.documentElement.classList.add('sm-locked');
    }
    if (!suggest && open.items.length >= SEARCH_FROM) {
      const search = make('input', 'sm-search');
      search.type = 'text';
      search.placeholder = 'Procurar…';
      search.autocomplete = 'off';
      search.setAttribute('aria-label', `Procurar em ${title}`);
      search.setAttribute('aria-controls', id);
      search.addEventListener('input', event => { event.stopPropagation(); filter(search.value); setActive(null); move('first'); place(); });
      search.addEventListener('change', event => event.stopPropagation());
      open.search = search;
      panel.append(search);
    }
    panel.append(list, empty);
    root.append(panel);
    // Uma janela <dialog> aberta fica acima de tudo: a lista precisa nascer dentro dela.
    (field.closest('dialog[open]') || doc.body).append(root);
    field.classList.add('is-menu-open');

    root.addEventListener('mousedown', event => { if (event.target !== open?.search) event.preventDefault(); });
    root.addEventListener('click', event => {
      event.stopPropagation();
      if (event.target === root) { close(); return; }
      const el = event.target.closest('.sm-option');
      if (el && open) choose(open.items.find(item => item.el === el));
    });
    list.addEventListener('mousemove', event => {
      const el = event.target.closest('.sm-option:not([aria-disabled])');
      if (el && open && el !== open.active) setActive(el, false);
    });
  }

  function openSelect(field) {
    if (field.disabled) return;
    const entries = [...field.options].map((option, index) => ({
      index, value: option.value, text: option.label || option.text, selected: option.selected,
      disabled: option.disabled || Boolean(option.parentElement.disabled), muted: !option.value,
      group: option.parentElement.tagName === 'OPTGROUP' ? option.parentElement.label : '',
      hidden: option.hidden || option.style.display === 'none',
    })).filter(entry => !entry.hidden);
    if (!entries.length) return;
    build(field, {entries});
    field.setAttribute('data-menu-open', '');
    place();
    const current = open.items.find(item => item.selected && !item.disabled) || choices()[0];
    if (current) setActive(current.el);
    // No celular o teclado só sobe se a pessoa tocar em "Procurar".
    (open.search && !open.sheet ? open.search : open.list).focus({preventScroll: true});
  }

  function openSuggestions(field) {
    const source = doc.getElementById(field.dataset.suggest);
    if (!source || field.readOnly || field.disabled) return;
    const typed = field.value;
    const entries = [...source.options].map(option => ({value: option.value, text: option.value, selected: option.value === typed})).filter(entry => entry.value);
    if (!entries.length) return;
    if (open?.field !== field) {
      build(field, {suggest: true, entries});
      field.setAttribute('aria-expanded', 'true');
      field.setAttribute('aria-controls', open.list.id);
    }
    const exact = entries.some(entry => entry.value === typed);
    if (!filter(exact ? '' : typed)) { close(); return; }
    setActive(null);
    place();
  }

  function toggleSelect(field) {
    if (open?.field === field) close(true);
    else openSelect(field);
  }

  /** O campo sob o ponto tocado: no toque o <select> não recebe o evento, para o aparelho não abrir a lista dele. */
  function selectAt(event) {
    const direct = event.target.closest?.('select');
    if (direct) return direct;
    if (!event.target.querySelectorAll || event.target === doc.documentElement) return null;
    if (event.detail || event.clientX || event.clientY) {
      for (const field of event.target.querySelectorAll('select')) {
        const box = field.getBoundingClientRect();
        if (box.width && event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom) return field;
      }
    }
    const label = event.target.closest('label');
    return label?.control instanceof HTMLSelectElement && !event.target.closest('a,button,input,textarea') ? label.control : null;
  }

  doc.addEventListener('mousedown', event => {
    const field = event.target.closest?.('select');
    if (event.button === 0 && eligible(field)) event.preventDefault();
  }, true);

  doc.addEventListener('click', event => {
    if (open?.root.contains(event.target)) return;
    const field = selectAt(event);
    if (eligible(field)) { event.preventDefault(); toggleSelect(field); return; }
    if (event.target.dataset?.suggest && open?.field !== event.target) openSuggestions(event.target);
  }, true);

  doc.addEventListener('pointerdown', event => {
    if (!open || open.root.contains(event.target) || event.target === open.field) return;
    if (!open.suggest && selectAt(event) === open.field) return;
    close();
  }, true);

  doc.addEventListener('keydown', event => {
    if (!open) {
      const field = event.target;
      const wants = event.key === ' ' || event.key === 'Enter' || event.key === 'ArrowDown' || event.key === 'ArrowUp';
      if (wants && !event.ctrlKey && !event.metaKey) {
        if (eligible(field)) { event.preventDefault(); openSelect(field); }
        else if (field.dataset?.suggest && event.key === 'ArrowDown') { event.preventDefault(); openSuggestions(field); }
      }
      return;
    }
    const keys = {ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8};
    if (!open.suggest && !open.search) Object.assign(keys, {Home: 'first', End: 'last'});
    if (event.key in keys) { event.preventDefault(); move(keys[event.key]); }
    else if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(true); }
    else if (event.key === 'Tab') close(true);
    else if (event.key === 'Enter' || (event.key === ' ' && !open.search && !open.suggest)) {
      if (event.target.closest?.('.sm-close')) return;
      const item = open.items.find(entry => entry.el === open.active);
      if (item || !open.suggest) { event.preventDefault(); event.stopPropagation(); choose(item); }
    } else if (!open.search && !open.suggest && event.key.length === 1 && !event.ctrlKey && !event.metaKey) {
      const available = choices(), start = available.findIndex(item => item.el === open.active) + 1;
      const found = [...available.slice(start), ...available.slice(0, start)].find(item => normalize(item.text).startsWith(normalize(event.key)));
      if (found) { event.preventDefault(); setActive(found.el); }
    }
  }, true);

  function adoptSuggestions(field) {
    if (!field.hasAttribute?.('list') || field.hasAttribute('data-native')) return;
    field.dataset.suggest = field.getAttribute('list');
    field.removeAttribute('list');
    field.setAttribute('role', 'combobox');
    field.setAttribute('aria-autocomplete', 'list');
  }

  doc.addEventListener('focusin', event => adoptSuggestions(event.target));
  doc.addEventListener('input', event => { if (event.isTrusted && event.target.dataset?.suggest) openSuggestions(event.target); });
  doc.addEventListener('focusout', event => { if (open?.suggest && event.target === open.field) close(); });
  addEventListener('resize', () => { if (open && !open.sheet) place(); });
  addEventListener('scroll', event => { if (open && !open.sheet && !open.root.contains(event.target)) place(); }, true);
  for (const type of ['htmx:beforeSwap', 'htmx:beforeHistorySave']) doc.addEventListener(type, () => close());
  addEventListener('pagehide', () => close());

  const start = () => doc.querySelectorAll('input[list]').forEach(adoptSuggestions);
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', start); else start();
  doc.addEventListener('htmx:load', start);
  doc.documentElement.classList.add('sm-ready');
  window.morcegoSelectMenu = {close};
})();
