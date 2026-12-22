from django import forms
from django.core.exceptions import ValidationError
from apps.catalog.models import Lot
from apps.core.utils import cents_to_reais
from apps.identity.documents import normalize_cpf
from .models import VehicleType

PAYMENT_METHODS = [("CASH", "Dinheiro"), ("PIX_MANUAL", "Pix direto na conta da equipe"), ("CARD_EXTERNAL", "Cartão na maquininha")]

STATE_CHOICES = [
    ("CE", "CE - Ceará"), ("PI", "PI - Piauí"), ("MA", "MA - Maranhão"), ("RN", "RN - Rio Grande do Norte"),
    ("PB", "PB - Paraíba"), ("PE", "PE - Pernambuco"), ("AL", "AL - Alagoas"), ("SE", "SE - Sergipe"),
    ("BA", "BA - Bahia"), ("PA", "PA - Pará"), ("TO", "TO - Tocantins"), ("DF", "DF - Distrito Federal"),
    ("GO", "GO - Goiás"), ("MG", "MG - Minas Gerais"), ("SP", "SP - São Paulo"), ("RJ", "RJ - Rio de Janeiro"),
    ("ES", "ES - Espírito Santo"), ("PR", "PR - Paraná"), ("SC", "SC - Santa Catarina"), ("RS", "RS - Rio Grande do Sul"),
    ("MT", "MT - Mato Grosso"), ("MS", "MS - Mato Grosso do Sul"), ("RO", "RO - Rondônia"), ("AC", "AC - Acre"),
    ("AM", "AM - Amazonas"), ("RR", "RR - Roraima"), ("AP", "AP - Amapá"),
]


class PaymentReceiptForm(forms.Form):
    method = forms.ChoiceField(label="Forma de recebimento", choices=PAYMENT_METHODS, required=False)
    amount = forms.DecimalField(label="Valor recebido (R$)", min_value=0.01, max_digits=10, decimal_places=2,
        localize=True, required=False, widget=forms.TextInput(attrs={"inputmode": "decimal", "placeholder": "120,00"}))
    payment_notes = forms.CharField(label="Identificação do recebimento", max_length=1000, required=False,
        help_text="Informe a referência do Pix, da maquininha ou a identificação do recebimento em dinheiro.", widget=forms.Textarea(attrs={"rows": 3}))
    received_confirmed = forms.BooleanField(label="Conferi e confirmo que o valor integral já foi recebido pela equipe.", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, (forms.CheckboxInput, forms.HiddenInput)):
                field.widget.attrs["class"] = "form-control"

    def clean(self):
        data = super().clean()
        if data.get("payment_state", "received") == "received":
            for name in ("method", "amount", "payment_notes", "received_confirmed"):
                if not data.get(name):
                    self.add_error(name, "Preencha e confirme o recebimento para registrar como pago.")
        return data


class LotChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.product.name} · {obj.title} · R$ {cents_to_reais(obj.price_cents)}"


class ManualRegistrationForm(PaymentReceiptForm):
    request_token = forms.CharField(widget=forms.HiddenInput)
    name = forms.CharField(label="Nome completo do piloto", max_length=150)
    cpf = forms.CharField(label="CPF do piloto", max_length=14, widget=forms.TextInput(attrs={"data-mask": "cpf", "inputmode": "numeric", "autocomplete": "off"}))
    email = forms.EmailField(label="E-mail do responsável (opcional)", max_length=254, required=False,
        help_text="Se não tiver, deixe em branco: o piloto entra no site com o CPF e o código do pedido, que está no comprovante.")
    phone = forms.CharField(label="WhatsApp", max_length=30, widget=forms.TextInput(attrs={"data-mask": "phone", "inputmode": "tel"}))
    city = forms.CharField(label="Cidade", max_length=100, widget=forms.TextInput(attrs={"list": "cidadesList", "autocomplete": "off"}))
    state = forms.ChoiceField(label="Estado (UF)", choices=STATE_CHOICES)
    team = forms.CharField(label="Equipe / moto clube", max_length=120, required=False)
    lot = LotChoice(label="Pacote e lote", queryset=Lot.objects.none(), empty_label="Selecione o pacote")
    shirt = forms.ChoiceField(label="Camiseta", required=False, choices=[])
    vehicle = forms.ChoiceField(label="Veículo / modalidade", choices=[("", "Selecione o veículo"), *VehicleType.choices],
        error_messages={"required": "Selecione o veículo do piloto."})
    notes = forms.CharField(label="Motivo / observação do cadastro manual", max_length=1000, widget=forms.Textarea(attrs={"rows": 3}))
    payment_state = forms.ChoiceField(label="Situação do pagamento", choices=[("link", "Enviar link de pagamento — vaga guardada sem prazo"),
        ("pending", "Aguardar pagamento — reserva por 35 minutos"),
        ("reserved", "Reservado — recebe depois, sem prazo"), ("received", "Pagamento integral já recebido"),
        ("sponsor", "Inscrição de patrocinador (não cobra)")])
    sponsor_name = forms.CharField(label="Nome do patrocinador", max_length=150, required=False,
        help_text="Escolha um patrocinador da lista ou digite o nome.",
        widget=forms.TextInput(attrs={"list": "event-sponsors", "autocomplete": "off", "placeholder": "Ex.: Loja do João"}))

    def __init__(self, *args, event, can_receive, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.catalog.offers import available_registration_lots
        self.fields["lot"].queryset = available_registration_lots(event)
        sizes = {"P", "M", "G", "GG", "XG"}
        from apps.catalog.models import ProductVariant
        sizes.update(ProductVariant.objects.filter(product__event=event, kind="SHIRT_SIZE").values_list("code", flat=True))
        self.fields["shirt"].choices = [("", "Sem camiseta / selecione o tamanho")] + [(size, size) for size in sorted(sizes)]
        if not can_receive:
            self.fields["payment_state"].choices = self.fields["payment_state"].choices[:3]

    def clean(self):
        data = super().clean()
        data["sponsor_name"] = " ".join((data.get("sponsor_name") or "").split())
        if data.get("payment_state") != "sponsor":
            data["sponsor_name"] = ""
        elif not data["sponsor_name"] and "sponsor_name" not in self.errors:
            self.add_error("sponsor_name", "Informe o nome do patrocinador.")
        return data

    def clean_cpf(self):
        return normalize_cpf(self.cleaned_data["cpf"])

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()

    def clean_phone(self):
        import re
        value = self.cleaned_data["phone"]
        if not 10 <= len(re.sub(r"\D", "", value)) <= 13:
            raise ValidationError("Informe um telefone com DDD.")
        return value
