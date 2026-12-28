#!/usr/bin/env bash
# Roda lint e testes em um contêiner descartável, sem tocar no Home Assistant em uso.
set -euo pipefail
cd "$(dirname "$0")"
docker build -q -t ha-huawei-ax2s-testes -f Dockerfile.testes . >/dev/null
roda() { docker run --rm --cpus 2 --memory 3g -v "$PWD:/projeto:ro" ha-huawei-ax2s-testes "$@"; }
roda sh -c "ruff check --no-cache . && ruff format --no-cache --check ." & lint=$!
roda python -m pytest -q -p no:cacheprovider -n 2 & testes=$!
falhou=0
wait $lint || falhou=1
wait $testes || falhou=1
exit $falhou
