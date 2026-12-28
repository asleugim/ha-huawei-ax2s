"""Coleta periódica dos dados do roteador."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, INTERVALO, PAUSA
from .roteador import (
    ErroRoteador,
    Leitura,
    LoginBloqueado,
    Roteador,
    RoteadorOcupado,
    SenhaRecusada,
    SessaoPerdida,
)

_LOGGER = logging.getLogger(__name__)

type HuaweiAx2sEntry = ConfigEntry[Coletor]


@dataclass(frozen=True, slots=True)
class Dados:
    """Última leitura e o que se sabe sobre ela."""

    leitura: Leitura
    lida_em: datetime
    ligado_desde: datetime
    pausada: bool = False


class Coletor(DataUpdateCoordinator[Dados]):
    """Lê o roteador a cada minuto."""

    config_entry: HuaweiAx2sEntry

    def __init__(self, hass: HomeAssistant, entry: HuaweiAx2sEntry, roteador: Roteador) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=INTERVALO,
        )
        self.roteador = roteador
        self._pausada_ate: datetime | None = None

    async def _async_update_data(self) -> Dados:
        agora = dt_util.utcnow()
        if self._pausada_ate and agora < self._pausada_ate:
            return self._em_pausa()
        self._pausada_ate = None

        try:
            leitura = await self.roteador.le()
        except SenhaRecusada as erro:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="senha_recusada"
            ) from erro
        except (SessaoPerdida, RoteadorOcupado, LoginBloqueado) as erro:
            _LOGGER.debug("Coleta pausada: %s", type(erro).__name__)
            self._pausada_ate = agora + PAUSA
            return self._em_pausa()
        except ErroRoteador as erro:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="falha_leitura",
                translation_placeholders={"erro": str(erro)},
            ) from erro
        return Dados(leitura, agora, self._ligado_desde(agora, leitura))

    def _em_pausa(self) -> Dados:
        if self.data is None:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="roteador_ocupado",
                retry_after=PAUSA.total_seconds(),
            )
        return replace(self.data, pausada=True)

    def _ligado_desde(self, agora: datetime, leitura: Leitura) -> datetime:
        calculado = agora - timedelta(seconds=leitura.sistema.ligado_ha)
        # A conta oscila alguns segundos a cada leitura; sem isto o histórico teria um
        # "reinício" novo por minuto.
        if self.data and abs(calculado - self.data.ligado_desde) < timedelta(minutes=2):
            return self.data.ligado_desde
        return calculado.replace(microsecond=0)
