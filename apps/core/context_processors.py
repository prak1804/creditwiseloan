from django.conf import settings


def app_context(request):
    from apps.ml_service.service import model_info
    return {"APP_NAME": "CreditWise", "MODEL_INFO": model_info(), "DEBUG": settings.DEBUG}
