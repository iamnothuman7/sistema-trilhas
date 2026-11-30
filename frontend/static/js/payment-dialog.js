(() => {
  const dialog = document.getElementById('payment-dialog');
  if (!dialog) return;
  const open = () => { if (!dialog.open) dialog.showModal(); };
  document.querySelectorAll('[data-open-payment]').forEach(button => button.addEventListener('click', open));
  dialog.querySelectorAll('[data-close-payment]').forEach(button => button.addEventListener('click', () => dialog.close()));
  dialog.addEventListener('close', () => document.querySelector('[data-open-payment]')?.focus());
  if (dialog.dataset.autoOpen !== 'false') open();
})();

/* Copiar o código do pedido (pensado para quem tem pouca familiaridade com celular). */
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-copy-code]');
  if (!button) return;
  const code = button.dataset.copyCode;
  try {
    await navigator.clipboard.writeText(code);
    button.textContent = 'Copiado!';
  } catch (_) {
    window.prompt('Copie o código do pedido:', code);
  }
});
