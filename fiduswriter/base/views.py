from base.json_util import json
import logging
import os
import random
from functools import lru_cache
from urllib.parse import urlparse

from httpx_ws import connect_ws
from django.contrib.auth import get_user_model
from django.conf import settings
from django.shortcuts import render
from django.utils.translation import get_language
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.i18n import JavaScriptCatalog
from django.contrib.sites.shortcuts import get_current_site
from django.contrib.flatpages.models import FlatPage
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.urls.exceptions import NoReverseMatch
from django.core.exceptions import ImproperlyConfigured

from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.models import SocialApp

from user.helpers import Avatars
from .decorators import ajax_required
from . import get_version
from .helpers.ws import (
    broadcast_url_is_safe,
    get_broadcast_secret,
    get_url_base,
)
from .models import Presence


logger = logging.getLogger(__name__)


FRONTEND_SETTINGS = {}


def _merge_json_catalog(path, catalog):
    """Read a messages.json file at *path* and merge its entries into
    *catalog*.  The ``""`` language-code key is skipped, and empty
    translations are ignored so that the source string is used unchanged
    (matching Django's gettext behavior for untranslated entries)."""
    if not os.path.isfile(path):
        return
    with open(path) as fh:
        pkg_catalog = json.load(fh)
    for msgid, msgstr in pkg_catalog.items():
        if msgid and msgstr:
            catalog[msgid] = msgstr


@lru_cache(maxsize=32)
def _load_npm_catalog(locale):
    """Build and return a dict of npm package translations for *locale*.

    The result is cached in memory so the JSON files are only read once
    per locale after a server restart.  Adding or updating npm packages
    requires a server restart (or a new transpile run) to pick up changes.
    """
    catalog = {}
    json_root = os.path.join(settings.PROJECT_PATH, "static-libs", "json")
    if os.path.isdir(json_root):
        for pkg_name in sorted(os.listdir(json_root)):
            _merge_json_catalog(
                os.path.join(
                    json_root,
                    pkg_name,
                    "locale",
                    locale,
                    "messages.json",
                ),
                catalog,
            )
    return catalog


class FidusJavaScriptCatalog(JavaScriptCatalog):
    """JavaScriptCatalog that includes translations from npm packages.

    On top of Django's own djangojs translations, this view reads the
    per-package locale files that were aggregated to
    ``static-libs/json/<pkg>/locale/<lang>/messages.json`` by the
    postinstall script in base/package.json5.

    Discovery is dynamic: every subdirectory under
    ``static-libs/json/`` that contains a ``locale/<lang>/messages.json``
    file is merged automatically.  Adding or removing an npm package
    requires no code changes here — only a ``transpile`` run so the
    postinstall script picks up the new package.

    The npm catalog is cached in memory (``functools.lru_cache``), so
    each locale's JSON files are read and parsed only once after a
    server restart.
    """

    def get_catalog(self):
        catalog = super().get_catalog()
        catalog.update(_load_npm_catalog(get_language()))
        return catalog


@lru_cache(maxsize=1)
def _hashed_static_map():
    """Return a map of original static path -> manifest-hashed URL.

    The editor and plugins load some stylesheets at runtime through
    ``staticUrl(path)``. That helper appends ``?v=<app version>``, which
    does not change between deployments, so a browser or CDN caching the URL
    keeps stale CSS after an upgrade. Instead, resolve any path through the
    manifest-hashed static storage so each content change yields a new URL
    and the runtime assets match the hashed ``<link>`` tags in the templates.

    The map is built generically from the staticfiles manifest (no per-plugin
    path list): every stylesheet/script the manifest knows about is exposed.
    The client falls back to the versioned URL for paths that are absent.
    """
    from django.contrib.staticfiles.storage import staticfiles_storage

    hashed = {}
    # ManifestStaticFilesStorage exposes original->hashed in hashed_files;
    # other storages have no such mapping (client falls back to the URL).
    manifest = getattr(staticfiles_storage, "hashed_files", None)
    if not manifest:
        return hashed

    for original in manifest:
        if not original.endswith((".css", ".js")):
            continue
        try:
            hashed[original] = staticfiles_storage.url(original)
        except (ValueError, OSError):
            # Not collected yet; the client falls back for this path.
            continue
    return hashed


def get_frontend_settings():
    """Return the settings dict to pass to the frontend as JSON.

    Plugins can add or override frontend settings by importing
    ``FRONTEND_SETTINGS`` during their ``AppConfig.ready()`` and updating
    the dictionary.
    """
    settings_dict = {
        "E2EE_MODE": settings.E2EE_MODE,
        "TWO_FACTOR_ENABLED": "django_otp" in settings.INSTALLED_APPS,
        "BRANDING_LOGO": settings.BRANDING_LOGO,
        "STATIC_URL": settings.STATIC_URL,
        "HASHED_STATIC_URLS": _hashed_static_map(),
        "REGISTRATION_OPEN": settings.REGISTRATION_OPEN,
        "SOCIALACCOUNT_OPEN": settings.SOCIALACCOUNT_OPEN,
        "PASSWORD_LOGIN": settings.PASSWORD_LOGIN,
        "CONTACT_EMAIL": settings.CONTACT_EMAIL,
        "IS_FREE": settings.IS_FREE,
        "TEST_SERVER": settings.TEST_SERVER,
        "DEBUG": settings.DEBUG,
        "CSRF_COOKIE_NAME": settings.CSRF_COOKIE_NAME,
        "SOURCE_MAPS": settings.SOURCE_MAPS,
        "USE_SERVICE_WORKER": settings.USE_SERVICE_WORKER,
        "MEDIA_MAX_SIZE": settings.MEDIA_MAX_SIZE,
        "FOOTER_LINKS": settings.FOOTER_LINKS,
        "LANGUAGES": settings.LANGUAGES,
        "VERSION": get_version(),
        "EDITOR_SAVE_MODE": settings.EDITOR_SAVE_MODE,
        "PRINT_ENGINE": getattr(
            settings, "PRINT_ENGINE", "paginate-for-print"
        ),
        "E2EE_ENABLED": settings.E2EE_MODE != "disabled",
        "APPS": list(
            filter(
                lambda app_name: app_name not in settings.HIDDEN_APPS,
                settings.INSTALLED_APPS,
            )
        ),
    }
    settings_dict.update(FRONTEND_SETTINGS)
    return settings_dict


@ensure_csrf_cookie
def app(request):
    """
    Load a page controlled by the JavaScript app.
    Used all user facing pages after login.
    """
    return render(
        request,
        "app.html",
        {
            "version": get_version(),
            "settings": json.dumps(get_frontend_settings()),
        },
    )


def api_404(request):
    """
    Show a 404 error within the API.
    """
    return render(request, "api_404.html", status=404)


@ajax_required
def configuration(request):
    """
    Load the configuration options of the page that are request dependent.
    Accepts both GET and POST for compatibility with maintenance page mode.
    """
    if len(settings.PORTS) < 2:
        ws_url_base = "/ws"
    else:
        # Get the Origin header safely with a fallback
        origin = request.headers.get("Origin")
        if not origin:
            # Use the current host as fallback
            protocol = "https" if request.is_secure() else "http"
            origin = f"{protocol}://{request.get_host()}"
        ws_url_base = get_url_base(origin, random.choice(settings.PORTS))
    socialaccount_providers = []
    for provider in get_adapter(request).list_providers(request):
        try:
            login_url = provider.get_login_url(request)
        except NoReverseMatch:
            # Provider is registered but its URLs are not installed.
            continue
        socialaccount_providers.append(
            {
                "id": provider.id,
                "name": provider.name,
                "login_url": login_url,
            }
        )
    response = {
        "language": request.LANGUAGE_CODE,
        "socialaccount_providers": socialaccount_providers,
        "ws_url_base": ws_url_base,
    }
    user = request.user
    if user.is_authenticated:
        user = (
            get_user_model()
            .objects.prefetch_related("emailaddress_set", "socialaccount_set")
            .get(id=user.id)
        )
        avatars = Avatars()
        response["user"] = {
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "name": user.readable_name,
            "last_name": user.last_name,
            "language": user.language,
            "preferences": user.preferences or {},
            "avatar": avatars.get_url(user),
            "emails": [],
            "socialaccounts": [],
            "is_authenticated": True,
        }

        for emailaddress in user.emailaddress_set.all():
            email = {
                "address": emailaddress.email,
            }
            if emailaddress.primary:
                email["primary"] = True
            if emailaddress.verified:
                email["verified"] = True
            response["user"]["emails"].append(email)
        for account in user.socialaccount_set.all():
            try:
                provider_account = account.get_provider_account()
                response["user"]["socialaccounts"].append(
                    {
                        "id": account.id,
                        "provider": account.provider,
                        "name": provider_account.to_str(),
                    }
                )
            except (KeyError, SocialApp.DoesNotExist, ImproperlyConfigured):
                # Social account provider has been removed.
                pass
        response["user"]["waiting_invites"] = user.invites_to.exists()

    else:
        response["user"] = {"is_authenticated": False}
    return JsonResponse(response, status=200)


def manifest_json(request):
    """
    Load the manifest.json.
    """
    return render(request, "manifest.json")


def service_worker_js(request):
    """
    Serve sw.js with Cache-Control: no-cache so browsers revalidate the
    service worker script with the server (conditional 304s still work)
    instead of serving a stale script from heuristic browser caching.
    """
    from django.views.static import serve as static_serve

    response = static_serve(
        request,
        path="sw.js",
        document_root=os.path.join(
            settings.PROJECT_PATH, "static-transpile/js"
        ),
    )
    response["Cache-Control"] = "no-cache"
    return response


# view is shown only in admin interface, so authentication is taken care of
def admin_console(request):
    """
    Load the admin console page.
    """
    return render(
        request,
        "admin/console.html",
        {
            "settings": json.dumps(get_frontend_settings()),
        },
    )


@ajax_required
@require_GET
@staff_member_required
def connection_info(request):
    """
    Return info about currently connected clients.
    """
    response = {}
    Presence.prune()
    response["sessions"] = Presence.objects.count()
    response["users"] = (
        Presence.objects.values_list("user", flat=True).distinct().count()
    )
    return JsonResponse(response, status=200)


def send_to_server(server_url, message, origin_header):
    # Send only a cookie-less service credential. The client's
    # headers (cookies, spoofed host values) are never passed on.
    with connect_ws(
        server_url,
        headers={
            "Origin": origin_header,
            "Authorization": f"Bearer {get_broadcast_secret()}",
            "User-Agent": "Fidus Writer",
        },
    ) as websocket:
        websocket.send_text(
            json.dumps(
                {"type": "system_message", "message": message, "s": 1, "c": 1}
            )
        )


def send_relay_to_server(server_url, message, origin_header):
    """Like :func:`send_to_server`, but wraps the payload in a
    ``relay_message`` envelope that the receiving server fans out only
    to its relay clients (other servers' services, the native
    websockets service) — never to browsers, which receive
    ``system_message`` envelopes as user-facing notifications."""

    with connect_ws(
        server_url,
        headers={
            "Origin": origin_header,
            "Authorization": f"Bearer {get_broadcast_secret()}",
            "User-Agent": "Fidus Writer",
        },
    ) as websocket:
        websocket.send_text(
            json.dumps(
                {"type": "relay_message", "message": message, "s": 1, "c": 1}
            )
        )


def _safe_is_same_domain(host, pattern):
    from django.utils.http import is_same_domain

    try:
        return is_same_domain(host, pattern)
    except ValueError:
        return False


def _relay_origin_header(server_url):
    """Origin header for a relay connection handshake. Built only from
    server-side values (stored broadcast URL / configured ALLOWED_HOSTS),
    never from client headers. Must pass the AllowedHostsOriginValidator
    on the receiving end."""
    parsed = urlparse(server_url)
    host = parsed.hostname or ""
    patterns = []
    for pattern in settings.ALLOWED_HOSTS or []:
        pattern = str(pattern).lower()
        parsed_pattern = urlparse(
            pattern if "//" in pattern else f"//{pattern}"
        )
        patterns.append(parsed_pattern.hostname or pattern)
    if "*" in patterns:
        return f"http://{host or 'localhost'}"
    if host and any(
        _safe_is_same_domain(host, p.lstrip(".")) for p in patterns if p
    ):
        chosen = host
    else:
        chosen = next((p for p in patterns if p and p != "*"), "localhost")
    return f"http://{chosen}"


@ajax_required
@require_POST
@staff_member_required
def send_system_message(request):
    """
    Send out a system message to all clients connected to the frontend.
    """
    response = {}
    message = request.JSON["message"]

    servers = set(
        Presence.objects.values_list("server_url", flat=True).distinct()
    )

    for server in servers:
        # Validate the stored URL immediately before connecting;
        # drop (self-heal) any row that does not point at a server-known
        # broadcast address.
        if not broadcast_url_is_safe(server):
            logger.warning(
                f"Removed presence with unsafe server_url: {server}"
            )
            Presence.objects.filter(server_url=server).delete()
            continue
        send_to_server(server, message, _relay_origin_header(server))

    return JsonResponse(response, status=200)


@ajax_required
@require_POST
def flatpage(request):
    """
    Models: `flatpages.flatpages`
    Context:
        flatpage
            `flatpages.flatpages` object
    """
    response = {}
    status = 404
    url = request.JSON["url"]
    site_id = get_current_site(request).id
    flatpage = FlatPage.objects.filter(url=url, sites=site_id).first()
    if flatpage:
        status = 200
        response["title"] = flatpage.title
        response["content"] = flatpage.content
    return JsonResponse(response, status=status)


def apply_language_cookie(response, language):
    """
    Write the Django language cookie to *response*.
    When *language* is falsy the cookie is deleted so that
    LocaleMiddleware falls back to Accept-Language / the site default.
    """
    if language:
        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            language,
            max_age=settings.LANGUAGE_COOKIE_AGE,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            secure=settings.LANGUAGE_COOKIE_SECURE,
            httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )
    else:
        response.delete_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            path=settings.LANGUAGE_COOKIE_PATH,
            domain=settings.LANGUAGE_COOKIE_DOMAIN,
            samesite=settings.LANGUAGE_COOKIE_SAMESITE,
        )


@require_POST
def set_language(request):
    """
    Set the active language. Accepts JSON (language key) or form POST.
    Replaces Django's built-in set_language for JSON-capable clients.
    """
    from django.utils.translation import check_for_language, activate

    language = request.JSON.get("language") or request.POST.get("language")
    if language and check_for_language(language):
        activate(language)
        response = JsonResponse({})
        apply_language_cookie(response, language)
        return response
    return JsonResponse({"error": "Invalid language code"}, status=400)
