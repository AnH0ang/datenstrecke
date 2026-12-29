{{/* The start of every name. It is short, because Kubernetes adds to the names of workers and has a limit of 63. */}}
{{- define "datenstrecke.fullname" -}}
{{- $default := ternary .Release.Name (printf "%s-%s" .Release.Name .Chart.Name) (contains .Chart.Name .Release.Name) -}}
{{- default $default .Values.fullnameOverride | trunc 32 | trimSuffix "-" -}}
{{- end }}

{{- define "datenstrecke.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{ default (include "datenstrecke.fullname" .) .Values.serviceAccount.name }}
{{- else -}}
{{ default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}

{{- define "datenstrecke.selectorLabels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "datenstrecke.labels" -}}
{{ include "datenstrecke.selectorLabels" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{/*
What all pods have in common. Takes root and user, and scheduling for a pool with nodes of its own.
Workers run the code of projects, so no pod gets a token for the API of Kubernetes. The variables that Kubernetes adds
for each service are off, because their names can collide with settings, such as MLFLOW_PORT.
*/}}
{{- define "datenstrecke.pod" -}}
{{- $scheduling := default dict .scheduling -}}
automountServiceAccountToken: false
enableServiceLinks: false
securityContext:
  runAsNonRoot: true
  runAsUser: {{ .user }}
  runAsGroup: {{ .user }}
  fsGroup: {{ .user }}
  fsGroupChangePolicy: OnRootMismatch
  seccompProfile:
    type: RuntimeDefault
{{- with .root.Values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with default .root.Values.nodeSelector $scheduling.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with default .root.Values.tolerations $scheduling.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

{{- define "datenstrecke.container" -}}
securityContext:
  allowPrivilegeEscalation: false
  capabilities:
    drop: [ALL]
{{- end }}

{{/* The spec of a volume claim. Takes size and storageClass, and accessMode if another pod shares the volume. */}}
{{- define "datenstrecke.claim" -}}
accessModes: [{{ default "ReadWriteOnce" .accessMode }}]
{{- with .storageClass }}
storageClassName: {{ . }}
{{- end }}
resources:
  requests:
    storage: {{ .size }}
{{- end }}

{{- define "datenstrecke.database.host" -}}
{{ default (printf "%s-postgres" (include "datenstrecke.fullname" .)) .Values.database.host }}
{{- end }}

{{/* The value of a variable from the Secret. Takes root and key. A pod does not start without the key. */}}
{{- define "datenstrecke.secret" -}}
valueFrom:
  secretKeyRef:
    name: {{ .root.Values.existingSecret }}
    key: {{ .key }}
{{- end }}

{{/* Read by libpq, for MLflow and the tools of PostgreSQL. */}}
{{- define "datenstrecke.database.env" -}}
- name: PGHOST
  value: {{ include "datenstrecke.database.host" . }}
- name: PGPORT
  value: {{ .Values.database.port | quote }}
- name: PGUSER
  value: {{ .Values.database.user }}
- name: PGPASSWORD
  {{- include "datenstrecke.secret" (dict "root" . "key" "POSTGRES_PASSWORD") | nindent 2 }}
- name: PGSSLMODE
  value: {{ include "datenstrecke.database.sslmode" . }}
{{- end }}

{{- define "datenstrecke.database.sslmode" -}}
{{ ternary "require" "prefer" .Values.database.tls }}
{{- end }}

{{/*
The address for the server, which does not read the variables of libpq. Kubernetes fills in the password from the
variable POSTGRES_PASSWORD, if that one comes first in the list.
*/}}
{{- define "datenstrecke.database.url" -}}
postgres://{{ .Values.database.user | urlquery }}:$(POSTGRES_PASSWORD)@{{ include "datenstrecke.database.host" . }}:{{ .Values.database.port }}/datenstrecke?sslmode={{ include "datenstrecke.database.sslmode" . }}
{{- end }}

{{/*
A container of the server's image: the web server, the runtime, the workers, the scheduler, and the job that migrates
the database. They are the same program with different arguments.
TRUSTED_HOSTS has the names under which pods and probes ask, and the server adds the one in APP_URL.
*/}}
{{- define "datenstrecke.server" -}}
{{- $name := include "datenstrecke.fullname" . -}}
{{- $defaults := dict
  "APP_NAME" "datenstrecke"
  "APP_URL" (printf "https://%s" .Values.host)
  "CACHE_STORE" "redis"
  "DATABASE_URL" (include "datenstrecke.database.url" .)
  "DATENSTRECKE_RUNTIME_HOST" (printf "%s-runtime" $name)
  "DATENSTRECKE_RUNTIME_URL" (printf "http://%s-runtime:8000" $name)
  "DATENSTRECKE_STORE" "/var/lib/datenstrecke/store"
  "LOG_CHANNEL" "stderr"
  "MAIL_FROM_ADDRESS" (printf "datenstrecke@%s" .Values.host)
  "MLFLOW_TRACKING_URI" (printf "http://%s-mlflow:5000/mlflow" $name)
  "QUEUE_CONNECTION" "redis"
  "TRUSTED_HOSTS" (printf "%s-web,%s-runtime,localhost" $name $name)
-}}
image: {{ .Values.image.repository }}:{{ default (printf "v%s" .Chart.AppVersion) .Values.image.tag }}
imagePullPolicy: {{ .Values.image.pullPolicy }}
{{ include "datenstrecke.container" . }}
envFrom:
  - secretRef:
      name: {{ .Values.existingSecret }}
env:
  # The Secret has them already. Named here, a pod says so when one is missing.
  - name: APP_KEY
    {{- include "datenstrecke.secret" (dict "root" . "key" "APP_KEY") | nindent 4 }}
  - name: POSTGRES_PASSWORD
    {{- include "datenstrecke.secret" (dict "root" . "key" "POSTGRES_PASSWORD") | nindent 4 }}
  - name: REDIS_URL
  {{- if .Values.redis.enabled }}
    value: redis://{{ $name }}-redis:6379
  {{- else }}
    {{- include "datenstrecke.secret" (dict "root" . "key" "REDIS_URL") | nindent 4 }}
  {{- end }}
  {{- range $key, $value := merge (dict) .Values.config $defaults }}
  - name: {{ $key }}
    value: {{ $value | quote }}
  {{- end }}
{{- end }}

{{/* The port and the probes of a container that answers requests: the web server and the runtime. */}}
{{- define "datenstrecke.serve" -}}
ports:
  - name: http
    containerPort: 8000
startupProbe:
  httpGet: &up
    path: /up
    port: http
    httpHeaders:
      - name: Host
        value: localhost
  periodSeconds: 2
  timeoutSeconds: 3
  failureThreshold: 60
readinessProbe:
  httpGet: *up
  timeoutSeconds: 3
# Only the process itself, because a restart helps against no failure of the database.
livenessProbe:
  tcpSocket:
    port: http
{{- end }}

{{/* Holds everything of the server back until the job has migrated the database. */}}
{{- define "datenstrecke.migrated" -}}
- name: migrated
  {{- include "datenstrecke.server" . | nindent 2 }}
  command:
    - sh
    - -c
    # The command succeeds with pending migrations as well, so its table has the answer.
    - |
      until status=$(datenstrecke-server migrate:status) && ! echo "$status" | grep -q " pending"; do sleep 2; done
{{- end }}

{{/* A volume that only one node can mount needs everything that uses it on that node. */}}
{{- define "datenstrecke.affinity" -}}
{{- if ne .Values.storage.accessMode "ReadWriteMany" -}}
affinity:
  podAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      - topologyKey: kubernetes.io/hostname
        labelSelector:
          matchLabels:
            {{- include "datenstrecke.selectorLabels" . | nindent 12 }}
          matchExpressions:
            - key: app.kubernetes.io/component
              operator: In
              values: [web, runtime, worker, scheduler]
{{- end }}
{{- end }}
