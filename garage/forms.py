from datetime import datetime, time

from django import forms
from django.utils import timezone

from core.models import Consent, Organization

# Згода потрібна лише споживачам: СТО і страховим (матриця доступу з паспорта).
# Інспектор працює без згоди, станція бачить лише власні тести.
CONSENT_ORG_KINDS = (Organization.Kind.SERVICE, Organization.Kind.INSURER)

SCOPE_HELP = {
    Consent.Scope.REPORT_SUMMARY: "Статус останнього тесту і критичні точки, без показників датчиків.",
    Consent.Scope.FULL_HISTORY: "Усі тести авто з показниками датчиків. Потрібно СТО для ремонту.",
}


class ConsentForm(forms.Form):
    grantee = forms.ModelChoiceField(
        queryset=Organization.objects.filter(kind__in=CONSENT_ORG_KINDS).order_by("name"),
        label="Організація",
        empty_label="Оберіть СТО або страхову",
        error_messages={"required": "Оберіть організацію.", "invalid_choice": "Цій організації не можна надати згоду."},
    )
    scope = forms.ChoiceField(
        choices=Consent.Scope.choices,
        label="Які дані відкрити",
        widget=forms.RadioSelect,
        error_messages={"required": "Оберіть обсяг даних."},
    )
    purpose = forms.CharField(
        max_length=200,
        label="Мета",
        help_text="Для чого організації дані, наприклад «Планове ТО».",
        error_messages={"required": "Вкажіть мету надання доступу."},
    )
    expires_on = forms.DateField(
        label="Діє до (включно)",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"required": "Вкажіть дату завершення згоди.", "invalid": "Вкажіть дату у форматі РРРР-ММ-ДД."},
    )

    def __init__(self, *args, vehicle, **kwargs):
        super().__init__(*args, **kwargs)
        self.vehicle = vehicle

    def clean_expires_on(self):
        expires_on = self.cleaned_data["expires_on"]
        if expires_on <= timezone.localdate():
            raise forms.ValidationError("Дата завершення має бути пізніше за сьогодні.")
        return expires_on

    def clean(self):
        cleaned = super().clean()
        grantee, scope = cleaned.get("grantee"), cleaned.get("scope")
        if grantee and scope:
            duplicate = any(
                c.is_active()
                for c in self.vehicle.consents.filter(grantee=grantee, scope=scope)
            )
            if duplicate:
                raise forms.ValidationError(
                    f"{grantee.name} уже має активну згоду з таким обсягом. "
                    "Відкличте її, якщо хочете змінити мету чи термін."
                )
        return cleaned

    def expires_at(self):
        """Кінець обраного дня за київським часом."""
        day_end = datetime.combine(self.cleaned_data["expires_on"], time(23, 59, 59))
        return timezone.make_aware(day_end)
