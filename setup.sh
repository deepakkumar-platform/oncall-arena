#!/usr/bin/env bash
# Creates the test cluster and installs the tools. Needs docker, kind, kubectl, helm, python3 and claude.
set -euo pipefail; cd "$(dirname "$0")"; . ./env.sh; CLUSTER="${CLUSTER:-oncall-arena}"; mkdir -p cluster helm logs results runs
kind get clusters | grep -qx "$CLUSTER" || kind create cluster --name "$CLUSTER" --image kindest/node:v1.37.0 --config kind.yaml --kubeconfig "$KUBECONFIG" --wait 90s
helm repo add prom https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo add chaos https://charts.chaos-mesh.org
helm repo update
up() { helm upgrade --install "$1" "$2" --version "$3" -n "$4" --create-namespace -f "values/$5.yaml" --wait --timeout 15m; }
up monitoring prom/kube-prometheus-stack 96.14.1 monitoring monitoring
up loki grafana/loki 7.8.0 logging loki
up alloy grafana/alloy 1.17.0 logging alloy
up chaos-mesh chaos/chaos-mesh 2.8.11 chaos-mesh chaos
kubectl apply -f manifests/platform.yaml
kubectl -n arena-probe rollout status deploy/prober --timeout=120s
echo "Ready. Next: python3 arena/arena.py validate --faults bad-image"
