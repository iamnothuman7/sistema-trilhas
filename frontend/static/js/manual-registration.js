(() => {
  for (const button of document.querySelectorAll('[data-copy-manual-link]')) {
    button.addEventListener('click', async () => {
      const input = document.getElementById(button.dataset.copyManualLink);
      const status = document.getElementById('manual-copy-status');
      try {
        await navigator.clipboard.writeText(input.value);
        status.textContent = 'Link copiado. Envie somente ao responsável pela inscrição.';
      } catch {
        input.focus(); input.select();
        status.textContent = 'Link selecionado. Use Copiar no seu dispositivo.';
      }
    });
  }
  const form = document.querySelector('[data-manual-registration]');
  if (!form) return;
  const catalog = JSON.parse(document.getElementById('manual-catalog').textContent);
  const lot = form.querySelector('[name="lot"]');
  const shirt = form.querySelector('[name="shirt"]');
  const payment = form.querySelector('[name="payment_state"]');
  const received = form.querySelector('[data-received-fields]');
  const total = form.querySelector('[data-manual-total]');
  const format = new Intl.NumberFormat('pt-BR', {style: 'currency', currency: 'BRL'});
  const sponsor = form.querySelector('[data-sponsor-fields]');
  const photoSubmit = form.querySelector('[data-photo-submit]');
  function refreshSizes() {
    const selected = catalog[lot.value];
    if (!selected) { total.textContent = 'Selecione o pacote para conferir o total.'; return; }
    const previous = shirt.value;
    shirt.replaceChildren();
    for (const size of selected.sizes) {
      const option = document.createElement('option');
      option.value = size.code;
      option.textContent = size.label + (size.extra ? ` (+ ${format.format(size.extra / 100)})` : '');
      shirt.append(option);
    }
    if (selected.sizes.some(size => size.code === previous)) shirt.value = previous;
    refreshTotal();
  }
  function refreshTotal() {
    const selected = catalog[lot.value];
    if (!selected) return;
    const size = selected.sizes.find(size => size.code === shirt.value);
    const value = format.format((selected.price + (size?.extra || 0)) / 100);
    total.textContent = payment.value === 'sponsor'
      ? `Total a cobrar: ${format.format(0)}. Inscrição de patrocinador (valor normal: ${value}).`
      : `Total da inscrição: ${value}. Valor conferido novamente ao salvar.`;
  }
  function toggle(section, visible) {
    if (!section) return;
    section.hidden = !visible;
    section.style.display = visible ? '' : 'none';
    for (const input of section.querySelectorAll('input, select, textarea')) input.disabled = !visible;
  }
  function refreshPayment() {
    toggle(received, payment.value === 'received');
    toggle(sponsor, payment.value === 'sponsor');
    // A arte diz "piloto confirmado": só depois do pagamento ou da isenção.
    if (photoSubmit) photoSubmit.hidden = payment.value === 'pending';
    refreshTotal();
  }
  lot.addEventListener('change', refreshSizes);
  shirt.addEventListener('change', refreshTotal);
  payment.addEventListener('change', refreshPayment);
  refreshSizes(); refreshPayment();
})();
