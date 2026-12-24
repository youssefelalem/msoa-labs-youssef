#!/usr/bin/env bash
# Lab 9 - Q2/Q3: from 3 replicas, apply a constant load, then let the HPA decide.
#   bash autoscaling.sh <scenario name> <logins per second>
cd "$(dirname "$0")/../../services/auth/k8s/lab9"
export MSYS_NO_PATHCONV=1
show() { echo "t=${SECONDS}s  $(kubectl get hpa auth-service --no-headers 2>/dev/null | awk '{print "HPA " $3 " " $4 "  min " $5 " max " $6 " replicas " $7}')"; }
echo "### $1: $2 logins/s"
kubectl delete hpa auth-service --ignore-not-found >/dev/null
kubectl scale deploy/auth-service --replicas=3 >/dev/null
kubectl rollout status deploy/auth-service --timeout=90s >/dev/null
SECONDS=0
kubectl exec lab9-client -- python /lab9/load.py "$2" 230 & load=$!
sleep 65
echo "--- 3 replicas, no HPA yet (t=${SECONDS}s): kubectl top pod -l app=auth --containers"
kubectl top pod -l app=auth --containers | grep -v mtls
kubectl apply -f hpa.yaml
for i in $(seq 9); do sleep 16; show; done
echo "--- final state"
kubectl top pod -l app=auth --containers | grep -v mtls
kubectl get deploy auth-service
kubectl describe hpa auth-service | grep -A20 '^Events' | grep -i rescale
wait $load
