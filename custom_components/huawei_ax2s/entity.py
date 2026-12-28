"""Base das entidades do roteador."""

from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NOME
from .coordinator import Coletor


class EntidadeRoteador(CoordinatorEntity[Coletor]):
    """Entidade que pertence ao roteador."""

    _attr_has_entity_name = True

    def __init__(self, coletor: Coletor, chave: str) -> None:
        super().__init__(coletor)
        sistema = coletor.data.leitura.sistema
        self._attr_unique_id = f"{sistema.mac}_{chave}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, sistema.mac)},
            connections={(CONNECTION_NETWORK_MAC, sistema.mac)},
            manufacturer="Huawei",
            model=sistema.modelo,
            name=NOME,
            sw_version=sistema.versao,
            hw_version=sistema.hardware,
            configuration_url=f"http://{coletor.config_entry.data[CONF_HOST]}",
        )
