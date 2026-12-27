REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "datenstrecke.authentication.backends.TokenAuthentication",
        "datenstrecke.authentication.backends.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["datenstrecke.api.permissions.HasScope"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "datenstrecke.api.schema.OperationSchema",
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
        "ApprovalStatus": ["waiting", "approved", "rejected", "expired"],
        "SessionStatus": [(name, name.title()) for name in ("starting", "running", "stopped", "failed")],
        "ChannelKind": ["webhook", "slack", "email"],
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
        "Action": ["build", "reuse", "inline", "keep"],
        "Template": ["empty", "churn", "bikeshare"],
    },
}
