/* Botão "Voltar" (setinha) de todas as páginas.
   Volta para a página anterior quando ela é deste site; se a pessoa chegou por um link de fora
   (WhatsApp, Instagram) ou abriu a página direto, vai para a página "mãe" (data-fallback). */
(() => {
  'use strict';
  if (window.trilhasBackButton) return;
  window.trilhasBackButton = true;
  const KEY = 'trilhas:pages';

  function remember() {
    try {
      const count = Number(sessionStorage.getItem(KEY) || 0);
      if (sessionStorage.getItem('trilhas:last') !== location.href) {
        sessionStorage.setItem(KEY, String(count + 1));
        sessionStorage.setItem('trilhas:last', location.href);
      }
    } catch (_) { /* navegação privada sem sessionStorage: usa só o fallback */ }
  }

  function cameFromThisSite() {
    try {
      if (Number(sessionStorage.getItem(KEY) || 0) > 1 && window.history.length > 1) return true;
    } catch (_) { /* ignore */ }
    try {
      return Boolean(document.referrer) && new URL(document.referrer).origin === location.origin && window.history.length > 1;
    } catch (_) {
      return false;
    }
  }

  function parentOf(button) {
    // /eventos/<evento>/molduras/ -> /eventos/<evento>/ ; demais áreas usam o destino informado no botão.
    const parts = location.pathname.split('/').filter(Boolean);
    if (parts[0] === 'eventos' && parts.length > 2) return `/eventos/${parts[1]}/`;
    return button.getAttribute('data-fallback') || '/';
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-back-button]');
    if (!button || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    if (cameFromThisSite()) {
      window.history.back();
    } else {
      window.location.assign(parentOf(button));
    }
  });

  remember();
  document.addEventListener('htmx:pushedIntoHistory', remember);
  document.addEventListener('htmx:afterSettle', remember);
})();
