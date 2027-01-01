from django.urls import path

from datenstrecke.registry.apis.anomalies import ModelStrangestListApi
from datenstrecke.registry.apis.cards import ModelCardExportApi, ModelCardSetApi, ModelNoteSetApi
from datenstrecke.registry.apis.code import ModelCodeGetApi, ModelNotebookCreateApi
from datenstrecke.registry.apis.evaluations import EvaluationCompareApi, EvaluationGetApi, EvaluationRowListApi
from datenstrecke.registry.apis.forecasts import ModelForecastApi
from datenstrecke.registry.apis.monitoring import ModelDriftGetApi, ModelDriftListApi, ModelQualityListApi
from datenstrecke.registry.apis.scores import ModelCounterfactualListApi, ModelFileScoreApi, ModelScoreApi
from datenstrecke.registry.apis.training import ModelTrainingGetApi
from datenstrecke.registry.apis.trees import ModelTogetherGetApi, ModelTreeGetApi
from datenstrecke.registry.apis.versions import ModelGetApi, ModelPointerMoveApi

MODEL = "projects/<slug:project>/models/<slug:node>"
VERSION = f"{MODEL}/versions/<slug:fingerprint>"
EVALUATION = "projects/<slug:project>/evaluations/<slug:node>/<slug:fingerprint>"

urlpatterns = [
    path(MODEL, ModelGetApi.as_view(), name="model-get"),
    path(f"{MODEL}/training", ModelTrainingGetApi.as_view(), name="model-training-get"),
    path(f"{MODEL}/code", ModelCodeGetApi.as_view(), name="model-code-get"),
    path(f"{MODEL}/notebook", ModelNotebookCreateApi.as_view(), name="model-notebook-create"),
    path(f"{MODEL}/pointer", ModelPointerMoveApi.as_view(), name="model-pointer-move"),
    path(f"{MODEL}/card", ModelCardSetApi.as_view(), name="model-card-set"),
    path(f"{MODEL}/drift", ModelDriftListApi.as_view(), name="model-drift-list"),
    path(
        f"{MODEL}/drift/<slug:dataset>/<slug:fingerprint>",
        ModelDriftGetApi.as_view(),
        name="model-drift-get",
    ),
    path(f"{MODEL}/quality", ModelQualityListApi.as_view(), name="model-quality-list"),
    path(f"{VERSION}/card", ModelCardExportApi.as_view(), name="model-card-export"),
    path(f"{VERSION}/note", ModelNoteSetApi.as_view(), name="model-note-set"),
    path(f"{VERSION}/score", ModelScoreApi.as_view(), name="model-score"),
    path(f"{VERSION}/counterfactuals", ModelCounterfactualListApi.as_view(), name="model-counterfactual-list"),
    path(f"{VERSION}/strangest", ModelStrangestListApi.as_view(), name="model-strangest-list"),
    path(f"{VERSION}/forecast", ModelForecastApi.as_view(), name="model-forecast"),
    path(f"{VERSION}/tree", ModelTreeGetApi.as_view(), name="model-tree-get"),
    path(f"{VERSION}/together", ModelTogetherGetApi.as_view(), name="model-together-get"),
    path(f"{VERSION}/file", ModelFileScoreApi.as_view(), name="model-file-score"),
    path(EVALUATION, EvaluationGetApi.as_view(), name="evaluation-get"),
    path(f"{EVALUATION}/compare", EvaluationCompareApi.as_view(), name="evaluation-compare"),
    path(f"{EVALUATION}/rows", EvaluationRowListApi.as_view(), name="evaluation-row-list"),
]
