from django import forms

from core.models import Consent

from telemetry.quality import VIN_REGEX

SCOPE_HELP = {
    Consent.Scope.REPORT_SUMMARY: "Стан авто за останнім тестом і перелік критичних точок, без показників датчиків.",
    Consent.Scope.FULL_HISTORY: "Усі тести авто з показниками датчиків. Потрібна згода власника саме на цей обсяг.",
}


class DataRequestForm(forms.Form):
    vin = forms.CharField(
        label="VIN автомобіля",
        max_length=17,
        help_text="17 символів: латинські літери (крім I, O, Q) і цифри.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false", "class": "vin-input"}),
    )
    scope = forms.ChoiceField(
        label="Обсяг даних",
        choices=Consent.Scope.choices,
        widget=forms.RadioSelect,
        initial=Consent.Scope.REPORT_SUMMARY,
    )
    purpose = forms.CharField(
        label="Мета запиту",
        max_length=200,
        help_text="Навіщо вам ці дані. Мета потрапляє в журнал аудиту.",
        error_messages={"required": "Вкажіть мету запиту."},
    )

    def clean_vin(self):
        vin = self.cleaned_data["vin"].strip().upper()
        if not VIN_REGEX.match(vin):
            raise forms.ValidationError("VIN має складатися з 17 символів: латинські літери, крім I, O, Q, і цифри.")
        return vin

    def clean_purpose(self):
        purpose = self.cleaned_data["purpose"].strip()
        if not purpose:
            raise forms.ValidationError("Вкажіть мету запиту.")
        return purpose
