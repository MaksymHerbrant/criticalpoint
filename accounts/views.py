from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from core.models import Role
from core.permissions import user_role

# Куди потрапляє кожна роль після входу (URL з паспорта проєкту).
ROLE_HOME = {
    Role.OWNER: "/garage/",
    Role.STATION_OPERATOR: "/station/",
    Role.MECHANIC: "/exchange/requests/",
    Role.INSURER: "/exchange/requests/",
    Role.INSPECTOR: "/exchange/requests/",
    Role.DG_ADMIN: "/governance/audit/",
}


@login_required
def home(request):
    role = user_role(request.user)
    if role in ROLE_HOME:
        return redirect(ROLE_HOME[role])
    if request.user.is_superuser:
        return redirect("/admin/")
    # Користувач без профілю або з невідомою роллю не отримує доступу до даних.
    return render(request, "accounts/no_role.html", status=403)
