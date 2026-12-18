import logging
import time

log = logging.getLogger("creditwise.request")


class RequestLogMiddleware:
    """Logs method, path, status and duration for API requests (no bodies, so no personal data)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        if request.path.startswith("/api/") and request.path != "/api/health/":
            uid = getattr(getattr(request, "user", None), "pk", None)
            log.info("%s %s %s %.0fms user=%s", request.method, request.path, response.status_code, (time.perf_counter() - start) * 1000, uid)
        return response
