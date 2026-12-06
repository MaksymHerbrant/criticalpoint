from .models import AuditEvent


def log_event(action, result, *, actor=None, actor_label="", object_type="", object_id="", details=None):
    """Єдиний спосіб писати в журнал аудиту. actor=None для анонімних і для станцій (тоді actor_label)."""
    profile = getattr(actor, "profile", None) if actor is not None else None
    return AuditEvent.objects.create(
        actor=actor,
        actor_label=actor_label or (actor.get_username() if actor is not None else ""),
        actor_role=profile.role if profile else "",
        action=action,
        object_type=object_type,
        object_id=str(object_id)[:40],
        result=result,
        details=details or {},
    )
