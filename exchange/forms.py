"""Форми для створення запиту на обмін даними (UC-04)."""
from django import forms

from core.models import Consent

SCOPE_HELP = {
    Consent.Scope.REPORT_SUMMARY: (
        "Підсумок останнього звіту: статус перевірки, критичні точки та коди несправностей (без сирої телеметрії)."
    ),
    Consent.Scope.FULL_HISTORY: (
        "Повна історія тестів автомобіля та показники датчиків (доступно лише механіку СТО за згодою власника)."
    ),
}


class DataRequestForm(forms.Form):
    vin = forms.CharField(
        label="VIN автомобіля",
        max_length=17,
        help_text="17 символів без пробілів (наприклад, WVWZZZ1JZXW000001).",
        error_messages={"required": "Введіть VIN автомобіля."},
    )
    scope = forms.ChoiceField(
        label="Обсяг даних",
        choices=Consent.Scope.choices,
        widget=forms.RadioSelect,
        error_messages={"required": "Оберіть обсяг даних."},
    )
    purpose = forms.CharField(
        label="Мета запиту",
        max_length=200,
        help_text="Наприклад: «Ремонт гальмівної системи», «Оцінка ризиків КАСКО», «Державний техконтроль».",
        error_messages={"required": "Вкажіть мету запиту даних."},
    )

    def clean_vin(self):
        vin = (self.cleaned_data.get("vin") or "").strip().upper()
        if not vin:
            raise forms.ValidationError("Введіть VIN автомобіля.")
        return vin

    def clean_purpose(self):
        purpose = (self.cleaned_data.get("purpose") or "").strip()
        if not purpose:
            raise forms.ValidationError("Вкажіть мету запиту даних.")
        return purpose
