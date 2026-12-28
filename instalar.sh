#!/usr/bin/env bash
# A pasta de configuração pode ser relativa ao diretório de quem chamou o script.
set -euo pipefail

if [[ $# != 1 || -z ${1:-} || ! -f "$1/configuration.yaml" ]]; then
    echo "Uso: bash instalar.sh /caminho/para/config (pasta com configuration.yaml)" >&2
    exit 2
fi

origem="$(dirname "$0")/custom_components/huawei_ax2s"
destino="$1/custom_components/huawei_ax2s"
if [[ -L "$destino" || -L "$destino/brand" || -L "$destino/translations" ]]; then
    echo "O destino é um link simbólico. Confira a instalação manualmente." >&2
    exit 1
fi

# Atualiza somente os arquivos distribuídos, preservando caches e arquivos locais.
mkdir -p "$destino/brand" "$destino/translations"
cp "$origem"/*.py "$origem"/*.json "$destino/"
cp "$origem"/brand/*.png "$destino/brand/"
cp "$origem"/translations/*.json "$destino/translations/"
echo "Instalado em $destino. Reinicie o Home Assistant."
