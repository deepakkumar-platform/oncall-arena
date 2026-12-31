export PATH=$HOME/.local/bin:$PATH
export ARENA=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export KUBECONFIG=$ARENA/cluster/kubeconfig
export HELM_REPOSITORY_CONFIG=$ARENA/helm/repositories.yaml HELM_REPOSITORY_CACHE=$ARENA/helm/cache
