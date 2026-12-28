"""Constantes da integração Huawei AX2S."""

from datetime import timedelta

DOMAIN = "huawei_ax2s"
NOME = "Roteador Huawei"

INTERVALO = timedelta(seconds=60)
# Insistir no login com o roteador cheio ou bloqueado prolonga o bloqueio.
PAUSA = timedelta(minutes=10)
