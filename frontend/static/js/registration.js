document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('registrationForm');
    if (!form) return;
    const container = document.getElementById('participantsContainer');
    const total = document.getElementById('registrationTotal');
    const addButton = document.getElementById('btnAddParticipant');
    const maxParticipants = Number(form.dataset?.maxParticipants) || 20;
    const formatter = new Intl.NumberFormat('pt-BR', {style: 'currency', currency: 'BRL'});
    const sameBuyer = document.getElementById('buyerIsParticipant');
    const buyerSummary = document.getElementById('buyerParticipantSummary');
    const identityFields = ['name', 'document', 'email', 'phone'];
    const originalValues = new WeakMap();
    const couponInput = document.getElementById('couponCode');
    const couponButton = document.getElementById('couponApply');
    const couponFeedback = document.getElementById('couponFeedback');
    let coupon = null;       // desconto já conferido no servidor
    let couponChecked = '';  // último código consultado
    form.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' && event.target.tagName === 'INPUT') {
            event.preventDefault();
            const fields = [...form.querySelectorAll('input,select,button[type="submit"]')].filter(el =>
                !el.disabled && el.type !== 'hidden' && el.getClientRects().length);
            fields[fields.indexOf(event.target) + 1]?.focus();
        }
    });

    function syncBuyer() {
        if (!sameBuyer) return;
        const rows = Array.from(container.querySelectorAll('[data-participant]'));
        if (buyerSummary) buyerSummary.hidden = !sameBuyer.checked;
        rows.forEach(function (row, index) {
            const linked = index === 0 && sameBuyer.checked;
            row.querySelectorAll('[data-participant-identity]').forEach(function (label) { label.hidden = linked; });
            identityFields.forEach(function (field) {
                const input = row.querySelector('[name="participant_' + field + '[]"]');
                if (linked) {
                    if (!originalValues.has(input)) originalValues.set(input, input.value);
                    input.value = form.querySelector('[name="purchaser_' + field + '"]').value;
                } else if (originalValues.has(input)) {
                    input.value = originalValues.get(input);
                    originalValues.delete(input);
                }
                if (field === 'name' || field === 'document') input.required = !linked;
            });
            row.querySelector('[data-remove-participant]').hidden = rows.length === 1 || linked;
            row.querySelector('[data-participant-title]').textContent = linked ? 'Sua inscrição' : 'Participante ' + (index + 1);
        });
    }

    function refresh() {
        let cents = 0;
        const participants = Array.from(container.querySelectorAll('[data-participant]'));
        addButton.disabled = participants.length >= maxParticipants;
        participants.forEach(function (participant, index) {
            participant.querySelector('[data-participant-title]').textContent = 'Participante ' + (index + 1);
            participant.querySelector('[data-remove-participant]').hidden = participants.length === 1;
            const product = participant.querySelector('[name="participant_product[]"]');
            const lot = participant.querySelector('[name="participant_lot[]"]');
            const shirt = participant.querySelector('[name="participant_shirt[]"]');
            [lot, shirt].forEach(function (select) {
                Array.from(select.options).forEach(function (option) {
                    option.hidden = option.dataset.product !== product.value;
                    option.disabled = option.hidden || option.dataset.soldOut === 'true';
                });
                if (!select.selectedOptions[0] || select.selectedOptions[0].disabled) {
                    const first = Array.from(select.options).find(function (option) { return !option.disabled; });
                    select.selectedIndex = first ? first.index : -1;
                }
            });
            cents += Number(lot.selectedOptions[0]?.dataset.cents || 0)
                + Number(shirt.selectedOptions[0]?.dataset.extraCents || 0);
        });

        const registrationCents = cents; // o cupom vale só para esta parte

        // Números extras de cada sorteio (adulto e infantil)
        const kinds = participants.map(function (p) { return p.querySelector('[name="participant_product[]"]')?.selectedOptions[0]?.dataset.kind || ''; });
        form.querySelectorAll('[data-raffle-box]').forEach(function (box) {
            const input = box.querySelector('[data-raffle-qty]');
            const summary = box.querySelector('[data-raffle-summary]');
            const kids = box.dataset.audience === 'INFANTIL';
            const freeNumbers = box.dataset.free === '1' ? kinds.filter(function (k) { return kids ? k === 'INFANTIL' : k !== 'INFANTIL'; }).length : 0;
            const qty = input ? (Number(input.value) || 0) : 0;
            const table = input ? JSON.parse(document.getElementById(input.name)?.textContent || '{}') : {};
            const extraCents = qty ? Number(table[String(qty)] || 0) : 0;
            cents += extraCents;
            const unit = Number(table['1'] || 0);
            const saving = unit * qty - extraCents;
            const total = freeNumbers + qty;
            if (summary) {
                summary.textContent = qty
                    ? `${qty} extra${qty > 1 ? 's' : ''}: ${formatter.format(extraCents / 100)}` + (saving > 0 ? ` (economia de ${formatter.format(saving / 100)})` : '') + ` · total de ${total} número${total > 1 ? 's' : ''} neste sorteio.`
                    : (freeNumbers ? `${freeNumbers} número${freeNumbers > 1 ? 's' : ''} grátis neste sorteio.` : (input ? 'Nenhum número extra escolhido.' : ''));
            }
            box.querySelectorAll('[data-raffle-pack]').forEach(function (chip) { chip.classList.toggle('is-selected', Number(chip.dataset.rafflePack) === qty); });
        });

        // Itens adicionais (AddOns)
        form.querySelectorAll('[data-addon-qty]').forEach(function (qtyInput) {
            const qty = Number(qtyInput.value) || 0;
            const price = Number(qtyInput.dataset.priceCents) || 0;
            cents += qty * price;
        });

        let discount = 0;
        if (coupon) {
            discount = Math.min(registrationCents, coupon.kind === 'PERCENT'
                ? Math.floor(registrationCents * coupon.percent_off / 100) : coupon.value_cents);
        }
        const couponSummary = document.getElementById('couponSummary');
        if (couponSummary) {
            couponSummary.hidden = !discount;
            document.getElementById('couponGross').textContent = formatter.format(cents / 100);
            document.getElementById('couponDiscount').textContent = '- ' + formatter.format(discount / 100);
        }
        cents -= discount;
        const free = discount > 0 && cents === 0;
        if (coupon && couponFeedback) {
            couponFeedback.textContent = free ? 'Cupom aplicado! Você não precisa pagar nada.' : 'Cupom aplicado! O total já está com o desconto.';
        }

        const formatted = formatter.format(cents / 100);
        total.textContent = formatted;
        const submitBtn = form.querySelector('.registration-submit');
        if (submitBtn && !submitBtn.disabled) {
            submitBtn.innerHTML = (free ? 'Confirmar inscrição sem pagar' : 'Conferir pedido (' + formatted + ')') + ' <i data-lucide="arrow-right" aria-hidden="true"></i>';
            if (window.renderTrilhasIcons) window.renderTrilhasIcons();
        }
        syncBuyer();
    }

    async function checkCoupon() {
        if (!couponInput || !couponButton) return;
        const code = couponInput.value.trim().toUpperCase();
        if (code === couponChecked && (coupon || !code)) return;
        couponChecked = code;
        coupon = null;
        couponFeedback.textContent = code ? 'Conferindo o cupom…' : '';
        couponFeedback.dataset.state = '';
        refresh();
        if (!code) return;
        const body = new FormData();
        body.append('coupon_code', code);
        body.append('csrfmiddlewaretoken', form.querySelector('[name="csrfmiddlewaretoken"]').value);
        let result;
        try {
            const response = await fetch(couponButton.dataset.url, {method: 'POST', body: body, credentials: 'same-origin', headers: {'Accept': 'application/json'}});
            result = await response.json();
        } catch (_) {
            result = {valid: false, message: 'Não conseguimos conferir agora. O cupom será conferido quando você enviar a inscrição.'};
        }
        if (couponChecked !== code) return; // o código mudou enquanto a resposta chegava
        coupon = result.valid ? result : null;
        couponFeedback.dataset.state = result.valid ? 'ok' : 'error';
        if (!result.valid) couponFeedback.textContent = result.message;
        refresh();
    }
    if (couponInput && couponButton) {
        couponButton.addEventListener('click', function () {
            if (!couponInput.value.trim()) { couponInput.focus(); return; }
            checkCoupon();
        });
        couponInput.addEventListener('change', checkCoupon);
        couponInput.addEventListener('input', function () {
            if (coupon && couponInput.value.trim().toUpperCase() !== couponChecked) {
                coupon = null; couponChecked = ''; couponFeedback.textContent = ''; refresh();
            }
        });
        // Código que voltou do rascunho ou de um envio com erro.
        setTimeout(checkCoupon, 0);
    }

    // Controle dos botões de incremento/decremento (-) (+)
    form.addEventListener('click', function (event) {
        const pack = event.target.closest('[data-raffle-pack]');
        if (pack) {
            const qtyInput = document.getElementById(pack.dataset.target);
            if (qtyInput) {
                const wanted = Number(pack.dataset.rafflePack) || 0;
                qtyInput.value = Number(qtyInput.value) === wanted ? 0 : Math.min(wanted, Number(qtyInput.max) || wanted);
                refresh();
            }
            return;
        }
        const btn = event.target.closest('.btn-stepper');
        if (btn) {
            const targetId = btn.dataset.stepTarget;
            const delta = Number(btn.dataset.delta) || 0;
            const input = document.getElementById(targetId);
            if (input) {
                const min = Number(input.min) || 0;
                const max = Number(input.max) || 999;
                const current = Number(input.value) || 0;
                const nextVal = Math.max(min, Math.min(max, current + delta));
                input.value = nextVal;
                refresh();
            }
        }
    });

    addButton.addEventListener('click', function () {
        if (container.querySelectorAll('[data-participant]').length >= maxParticipants) return;
        const participant = container.querySelector('[data-participant]').cloneNode(true);
        participant.querySelectorAll('input').forEach(function (input) { input.value = ''; });
        container.appendChild(participant);
        refresh();
        participant.querySelector('input').focus();
        if (window.renderTrilhasIcons) window.renderTrilhasIcons();
    });
    container.addEventListener('click', function (event) {
        const remove = event.target.closest('[data-remove-participant]');
        if (remove && container.querySelectorAll('[data-participant]').length > 1) {
            remove.closest('[data-participant]').remove();
            refresh();
        }
    });
    container.addEventListener('change', refresh);
    if (sameBuyer) {
        sameBuyer.addEventListener('change', syncBuyer);
        form.addEventListener('input', function (event) {
            if (event.target.name?.startsWith('purchaser_')) syncBuyer();
        });
        form.addEventListener('submit', syncBuyer);
    }
    refresh();
});
