import re
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .audit import log_event
from .models import AuditEvent


_VIN_IN_PATH = re.compile(r"[A-HJ-NPR-Z0-9]{17}")


def _mask_vins_in(text):
    """DEF-01: повний VIN не потрапляє в журнал аудиту навіть через адресу сторінки."""
    return _VIN_IN_PATH.sub(lambda m: mask_vin(m.group(0)), text)


def user_role(user):
    if not user.is_authenticated:
        return None
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if user_role(request.user) not in roles:
                log_event(
                    AuditEvent.Action.ACCESS_DENIED,
                    AuditEvent.Result.DENIED,
                    actor=request.user,
                    object_type="url",
                    object_id=_mask_vins_in(request.path),
                    details={"required_roles": list(roles)},
                )
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def mask_vin(vin):
    return vin[:3] + "*" * 11 + vin[-3:]
