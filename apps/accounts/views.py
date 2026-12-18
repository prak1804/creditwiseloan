import logging

from django.contrib import messages
from django.contrib.auth import login, logout
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_POST
from drf_spectacular.utils import extend_schema
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from .forms import EmailLoginForm
from .serializers import TokenRequestSerializer, UserSerializer

log = logging.getLogger("creditwise.auth")
MAX_ATTEMPTS, WINDOW = 5, 300  # 5 failed attempts per 5 minutes per (IP, email)


def _client_ip(request):
    return (request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR", "unknown"))


def _key(request, email):
    return f"login-fail:{_client_ip(request)}:{(email or '').lower()}"


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = EmailLoginForm(request, data=request.POST or None)
    locked = False
    if request.method == "POST":
        key = _key(request, request.POST.get("email"))
        if cache.get(key, 0) >= MAX_ATTEMPTS:
            locked = True
            form.is_valid()
            form.errors.clear()
            form.add_error(None, "Too many failed attempts. Please wait 5 minutes and try again.")
            log.warning("login locked ip=%s", _client_ip(request))
        elif form.is_valid():
            cache.delete(key)
            login(request, form.user)
            request.session.cycle_key()
            log.info("login ok user=%s", form.user.pk)
            nxt = request.POST.get("next") or request.GET.get("next")
            if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(nxt)
            return redirect("dashboard")
        else:
            cache.set(key, cache.get(key, 0) + 1, WINDOW)
            log.info("login failed ip=%s", _client_ip(request))
    status = 429 if locked else 200
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")}, status=status)


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("login")


@extend_schema(responses=UserSerializer, tags=["auth"])
@api_view(["GET"])
def me(request):
    return Response(UserSerializer(request.user).data)


class LoginRateThrottle(ScopedRateThrottle):
    scope = "login"


@extend_schema(request=TokenRequestSerializer, responses={200: {"type": "object", "properties": {"token": {"type": "string"}}}}, tags=["auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def obtain_token(request):
    """Exchange email + password for an API token (for non-browser API clients)."""
    s = TokenRequestSerializer(data=request.data, context={"request": request})
    s.is_valid(raise_exception=True)
    token, _ = Token.objects.get_or_create(user=s.validated_data["user"])
    return Response({"token": token.key})
