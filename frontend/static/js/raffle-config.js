/* Configuração do sorteio: pacotes em tabela e prévia do preço que o comprador paga.
   O campo de texto "packages_text" continua sendo o que vai para o servidor (funciona sem JS). */
(() => {
  'use strict';
  const MAX_PER_SALE = 50;
  const money = cents => (cents / 100).toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'});
  const toCents = raw => {
    const clean = String(raw || '').replace(/R\$|\s/g, '').replace(/\./g, '').replace(',', '.');
    const value = Number(clean);
    return Number.isFinite(value) && value > 0 ? Math.round(value * 100) : null;
  };
  const fromCents = cents => (cents / 100).toFixed(2).replace('.', ',');

  function parse(text) {
    return String(text || '').split(/[;\n]/).map(chunk => chunk.trim()).filter(Boolean).map(chunk => {
      const [qty, price] = chunk.split('=');
      return {qty: parseInt(qty, 10) || '', cents: toCents(price)};
    });
  }

  function cheapest(unit, packs, quantity) {
    const best = [0];
    const options = [[1, unit], ...packs.map(p => [p.qty, p.cents])];
    for (let total = 1; total <= quantity; total += 1) {
      best[total] = null;
      for (const [size, cost] of options) {
        if (size <= total && best[total - size] != null) {
          const candidate = best[total - size] + cost;
          if (best[total] == null || candidate < best[total]) best[total] = candidate;
        }
      }
    }
    return best[quantity];
  }

  function init() {
    const form = document.getElementById('raffle-config-form');
    if (!form || form.dataset.ready) return;
    form.dataset.ready = 'true';
    const source = form.querySelector('[name="packages_text"]');
    const unitInput = form.querySelector('[name="quota_price"]');
    const preview = document.getElementById('raffle-price-preview');
    if (!source) return;

    const editor = document.createElement('div');
    editor.className = 'raffle-packages';
    editor.innerHTML = '<div class="raffle-packages-rows"></div>' +
      '<button type="button" class="btn btn-secondary btn-sm" data-add-package>+ Adicionar pacote</button>';
    source.insertAdjacentElement('afterend', editor);
    source.hidden = true;
    const rows = editor.querySelector('.raffle-packages-rows');

    function addRow(qty = '', cents = null) {
      const row = document.createElement('div');
      row.className = 'raffle-package-row';
      row.innerHTML = '<label>Quantidade<input type="number" min="2" max="' + MAX_PER_SALE + '" inputmode="numeric" class="form-control" data-qty placeholder="5"></label>' +
        '<span aria-hidden="true">números por</span>' +
        '<label>Valor total (R$)<input type="text" inputmode="decimal" class="form-control" data-price placeholder="80,00"></label>' +
        '<button type="button" class="btn btn-secondary btn-sm" data-remove-package aria-label="Remover pacote">Remover</button>';
      row.querySelector('[data-qty]').value = qty;
      row.querySelector('[data-price]').value = cents ? fromCents(cents) : '';
      rows.appendChild(row);
      return row;
    }

    function collect() {
      return [...rows.querySelectorAll('.raffle-package-row')].map(row => ({
        qty: parseInt(row.querySelector('[data-qty]').value, 10),
        cents: toCents(row.querySelector('[data-price]').value),
      })).filter(p => p.qty || p.cents);
    }

    function sync() {
      const packs = collect();
      source.value = packs.filter(p => p.qty && p.cents).map(p => `${p.qty}=${fromCents(p.cents)}`).join('; ');
      renderPreview(packs.filter(p => p.qty >= 2 && p.cents));
    }

    function renderPreview(packs) {
      if (!preview) return;
      const unit = toCents(unitInput?.value);
      preview.hidden = !unit;
      if (!unit) return;
      const list = preview.querySelector('ul');
      const amounts = [...new Set([1, 2, 3, ...packs.map(p => p.qty), 10, 20])].filter(n => n <= MAX_PER_SALE).sort((a, b) => a - b);
      list.innerHTML = '';
      amounts.forEach(qty => {
        const total = cheapest(unit, packs, qty);
        const saving = unit * qty - total;
        const item = document.createElement('li');
        item.innerHTML = `<span>${qty} número${qty > 1 ? 's' : ''}</span><strong>${money(total)}</strong>` +
          (saving > 0 ? `<small>economiza ${money(saving)}</small>` : '');
        list.appendChild(item);
      });
    }

    parse(source.value).forEach(p => addRow(p.qty, p.cents));
    if (!rows.children.length) addRow();
    editor.addEventListener('click', event => {
      if (event.target.closest('[data-add-package]')) { addRow().querySelector('input').focus(); sync(); }
      const remove = event.target.closest('[data-remove-package]');
      if (remove) { remove.closest('.raffle-package-row').remove(); if (!rows.children.length) addRow(); sync(); }
    });
    editor.addEventListener('input', sync);
    unitInput?.addEventListener('input', sync);
    form.addEventListener('submit', sync);
    sync();
  }

  init();
  if (!window.trilhasRaffleConfig) {
    window.trilhasRaffleConfig = true;
    document.addEventListener('DOMContentLoaded', init);
    document.addEventListener('htmx:load', init);
  }
})();
