from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.ml_service import service as ml

from .services import dashboard_summary


@extend_schema(tags=["analytics"], summary="Live dashboard statistics from the database", responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
def summary(request):
    return Response(dashboard_summary())


@extend_schema(tags=["analytics"], summary="Offline evaluation metrics, explainability and fairness for the deployed model", responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
def model_metrics(request):
    m = ml.metadata()
    if not m:
        return Response({"error": {"code": "model_unavailable", "message": "Model metadata not found.", "details": {}}}, status=503)
    ex, fa = ml.explainability(), ml.fairness()
    return Response({
        "model": ml.model_info(),
        "target_definition": m["target_definition"],
        "dataset": m["dataset"], "split": m["split"], "training_config": m["training_config"],
        "metrics": m["metrics"], "calibration": m["calibration"], "threshold_table": m["threshold_table_validation"],
        "model_comparison": m["model_comparison"], "feature_schema": m["feature_schema"],
        "global_importance": ex.get("global_importance", []), "explainability_disclaimer": ex.get("disclaimer"),
        "explanation_space": ex.get("output_space"),
        "fairness": {k: fa.get(k) for k in ["method", "overall", "ablation_with_sensitive_features", "proxy_check", "notes", "min_group_size_for_conclusions"]}
                    | {"by_group": {c: v for c, v in (fa.get("by_group_oof") or {}).items()}},
    })
