from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .audit import log_event
from .models import AuditEvent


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
                    object_id=request.path,
                    details={"required_roles": list(roles)},
                )
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def mask_vin(vin):
    return vin[:3] + "*" * 11 + vin[-3:]
