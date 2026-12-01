{{/* URL prefix of the app: "/<name>" for team projects, "" for the lab's own site served at "/" (platform.path). */}}
{{- define "app.basePath" -}}
{{- $path := .Values.platform.path | default (printf "/%s" (required "platform.name is required" .Values.platform.name)) -}}
{{- trimSuffix "/" $path -}}
{{- end -}}
{{- define "app.image" -}}ghcr.io/{{ lower (required "platform.repo is required" .Values.platform.repo) }}:{{ required "image.tag is required" .Values.image.tag }}{{- end -}}
{{- define "app.labels" -}}
app.kubernetes.io/name: {{ .Values.platform.name }}
app.kubernetes.io/instance: {{ .Values.platform.name }}-{{ .Values.platform.env }}
app.kubernetes.io/version: {{ .Values.image.tag | quote }}
app.kubernetes.io/managed-by: argocd
labse.ce.undip.ac.id/env: {{ .Values.platform.env }}
{{- end -}}
{{- define "app.selector" -}}
app.kubernetes.io/name: {{ .Values.platform.name }}
{{- end -}}
