import time

from django.db import connection
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.ml_service import service as ml


@extend_schema(tags=["system"], summary="Liveness/readiness: database and model status", responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request):
    t = time.perf_counter()
    db_ok, model_ok, db_vendor = True, True, connection.vendor
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1"); c.fetchone()
    except Exception:
        db_ok = False
    try:
        m = ml.get_model()
        version = m.version
    except ml.ModelUnavailable:
        model_ok, version = False, None
    ok = db_ok and model_ok
    return Response({"status": "ok" if ok else "degraded", "database": {"ok": db_ok, "vendor": db_vendor},
                     "model": {"loaded": model_ok, "version": version}, "elapsed_ms": round((time.perf_counter() - t) * 1000, 1)},
                    status=200 if ok else 503)
