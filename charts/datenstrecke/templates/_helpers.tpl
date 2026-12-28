{{/* The start of every name. It is short, because Kubernetes adds to the names of workers and has a limit of 63. */}}
{{- define "datenstrecke.name" -}}
{{- $name := ternary .Release.Name (printf "%s-datenstrecke" .Release.Name) (contains "datenstrecke" .Release.Name) -}}
{{- $name | trunc 32 | trimSuffix "-" -}}
{{- end }}

{{- define "datenstrecke.selector" -}}
app.kubernetes.io/name: datenstrecke
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "datenstrecke.labels" -}}
{{ include "datenstrecke.selector" . }}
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
{{ default (printf "%s-postgres" (include "datenstrecke.name" .)) .Values.database.host }}
{{- end }}

{{- define "datenstrecke.database.password" -}}
valueFrom:
  secretKeyRef:
    name: {{ .Values.existingSecret }}
    key: POSTGRES_PASSWORD
{{- end }}

{{/* Read by libpq, so that a password with special characters needs no escaping in an address. */}}
{{- define "datenstrecke.database.env" -}}
- name: PGHOST
  value: {{ include "datenstrecke.database.host" . }}
- name: PGPORT
  value: {{ .Values.database.port | quote }}
- name: PGUSER
  value: {{ .Values.database.user }}
- name: PGPASSWORD
  {{- include "datenstrecke.database.password" . | nindent 2 }}
- name: PGSSLMODE
  value: {{ ternary "require" "prefer" .Values.database.tls }}
{{- end }}

{{/* A container of the API server's image: the API, the workers, and the job that migrates the database. */}}
{{- define "datenstrecke.server" -}}
{{- $name := include "datenstrecke.name" . -}}
{{- $defaults := dict
  "DATABASE_URL" "postgres:///datenstrecke"
  "DATENSTRECKE_HOST" .Values.host
  "DATENSTRECKE_STORE" "/var/lib/datenstrecke/store"
  "MLFLOW_DISABLE_AGENT_HINT" "1"
  "MLFLOW_TRACKING_URI" (printf "http://%s-mlflow:5000/mlflow" $name)
  "TEMPORAL_ADDRESS" (printf "%s-temporal:7233" $name)
-}}
image: {{ .Values.image.registry }}/datenstrecke-server:{{ default (printf "v%s" .Chart.AppVersion) .Values.image.tag }}
imagePullPolicy: {{ .Values.image.pullPolicy }}
{{ include "datenstrecke.container" . }}
envFrom:
  - secretRef:
      name: {{ .Values.existingSecret }}
env:
  {{- include "datenstrecke.database.env" . | nindent 2 }}
  # Where the proxy finds the notebook sessions of a worker.
  - name: DATENSTRECKE_WORKER_HOST
    valueFrom:
      fieldRef:
        fieldPath: status.podIP
  {{- range $key, $value := merge (dict) .Values.config $defaults }}
  - name: {{ $key }}
    value: {{ $value | quote }}
  {{- end }}
{{- end }}

{{/* Holds the API and the workers back until the job has migrated the database. */}}
{{- define "datenstrecke.migrated" -}}
- name: migrated
  {{- include "datenstrecke.server" . | nindent 2 }}
  command: [sh, -c, "until python manage.py migrate --check; do sleep 2; done"]
{{- end }}

{{/*
A config of docker-compose.yml, which is a symbolic link in the chart, so that both deployments have the same gates.
Takes root and name. Compose writes $$ for a plain $.
*/}}
{{- define "datenstrecke.config" -}}
{{- $compose := .root.Files.Get "files/docker-compose.yml" | fromYaml -}}
{{- index $compose.configs .name "content" | replace "$$" "$" -}}
{{- end }}

{{/* A volume that only one node can mount needs the API and all workers on that node. */}}
{{- define "datenstrecke.affinity" -}}
{{- if ne .Values.storage.accessMode "ReadWriteMany" -}}
affinity:
  podAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      - topologyKey: kubernetes.io/hostname
        labelSelector:
          matchLabels:
            {{- include "datenstrecke.selector" . | nindent 12 }}
          matchExpressions:
            - key: app.kubernetes.io/component
              operator: In
              values: [api, worker]
{{- end }}
{{- end }}
