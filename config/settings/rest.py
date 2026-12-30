from config.env import env

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "datenstrecke.authentication.backends.TokenAuthentication",
        "datenstrecke.authentication.backends.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["datenstrecke.api.permissions.HasScope"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "datenstrecke.api.schema.OperationSchema",
    # Limits count the client, which stands so far from the end of `X-Forwarded-For`. The proxy of the stack adds whom
    # it sees. If that is a proxy of the operator, the client is the one before. If not, it drops all others, so there
    # is only one.
    "NUM_PROXIES": env.int("DATENSTRECKE_PROXY_HOPS", default=2),
    "EXCEPTION_HANDLER": "drf_standardized_errors.handler.exception_handler",
}

DRF_STANDARDIZED_ERRORS = {
    "EXCEPTION_HANDLER_CLASS": "datenstrecke.api.exception_handlers.ExceptionHandler",
    "ALLOWED_ERROR_STATUS_CODES": [],
}

SPECTACULAR_SETTINGS = {
    "TITLE": "datenstrecke",
    "VERSION": "1",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "SCHEMA_PATH_PREFIX_TRIM": True,
    "COMPONENT_SPLIT_REQUEST": True,
    "SERVERS": [{"url": "/api/v1"}],
    "POSTPROCESSING_HOOKS": ["drf_standardized_errors.openapi_hooks.postprocess_schema_enums"],
    "ENUM_GENERATE_CHOICE_DESCRIPTION": False,
    "ENUM_NAME_OVERRIDES": {
        "RunStatus": [(name, name.title()) for name in ("queued", "running", "succeeded", "failed", "cancelled")],
        "ExecutionStatus": [
            "queued",
            "running",
            "waiting",
            "built",
            "reused",
            "kept",
            "inlined",
            "failed",
            "skipped",
        ],
        "Trust": ["certified", "deprecated"],
        "CatalogKind": ["table", "evaluation", "model", "report", "flow", "column"],
        "ApprovalStatus": ["waiting", "approved", "rejected", "expired"],
        "SessionStatus": [(name, name.title()) for name in ("starting", "running", "stopped", "failed")],
        "PackageAction": [(name, name.title()) for name in ("set", "remove")],
        "PackageStatus": [
            (name, name.title()) for name in ("queued", "locking", "installing", "saving", "done", "failed")
        ],
        "LanguageModelType": ["openai", "anthropic", "named"],
        "ConnectedModelType": ["openai", "anthropic"],
        "ChannelKind": ["webhook", "slack", "teams", "discord", "email"],
        "BindingKind": ["prod", "dev"],
        "Environments": ["all", "prod", "dev"],
        "CheckStatus": ["passed", "failed", "waiting"],
        "CheckSummary": ["none", "passed", "warned", "failed", "waiting"],
        "CheckSeverity": ["error", "warn"],
        "DiagnosticSeverity": ["error", "warning"],
        "ChangeStatus": ["added", "changed", "removed"],
        "EntryKind": ["directory", "file", "table"],
        "InboxKind": ["approval", "run", "check"],
        "PrincipalKind": ["person", "service", "group"],
        "SampleKind": ["first", "last", "random", "key", "filter"],
        "Action": ["build", "reuse", "inline", "keep"],
        "Template": ["empty", "churn", "bakery", "bikeshare"],
        "FilterOp": ["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"],
        "ChartKind": ["bar", "line", "area", "histogram", "scatter", "box", "heatmap", "figure"],
        "ChartMeasure": ["count", "sum", "mean", "median", "min", "max", "distinct"],
        "ChartEvery": ["auto", "hour", "day", "week", "month", "quarter", "year"],
        "ChartAxis": ["category", "number", "time"],
        "RelationMeasure": ["pearson", "correlation_ratio", "cramers_v"],
        "DriftMeasure": ["psi", "jensen_shannon", "kolmogorov_smirnov", "total_variation"],
        "DriftKind": ["number", "time", "category", "text"],
        "BuildStatus": ["passed", "warned", "failed"],
    },
}
