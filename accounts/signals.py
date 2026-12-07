"""Запис подій входу в журнал аудиту (UC-01, FR про аудит)."""
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from core.audit import log_event
from core.models import AuditEvent


def _client_ip(request):
    if request is None:
        return ""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    log_event(
        AuditEvent.Action.LOGIN,
        AuditEvent.Result.SUCCESS,
        actor=user,
        object_type="user",
        object_id=user.pk,
        details={"ip": _client_ip(request)},
    )


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    # Пароль ніколи не записуємо: Django вже маскує його в credentials, але беремо лише логін.
    username = (credentials or {}).get("username", "")
    log_event(
        AuditEvent.Action.LOGIN_FAILED,
        AuditEvent.Result.DENIED,
        actor_label=username[:150],
        object_type="user",
        details={"ip": _client_ip(request)},
    )
