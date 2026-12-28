"""Sensores de ligado e desligado do roteador."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Coletor, HuaweiAx2sEntry
from .entity import EntidadeRoteador
from .roteador import Leitura


@dataclass(frozen=True, kw_only=True)
class DescricaoBinaria(BinarySensorEntityDescription):
    """Descrição com as funções que extraem valor e atributos."""

    valor: Callable[[Leitura], bool]
    atributos: Callable[[Leitura], dict[str, Any]] | None = None


DESCRICOES = (
    DescricaoBinaria(
        key="ligacao",
        translation_key="ligacao",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        valor=lambda x: x.ligacao.conectada,
        atributos=lambda x: {"rede_wifi": x.ligacao.rede_wifi},
    ),
    DescricaoBinaria(key="wifi_24", translation_key="wifi_24", valor=lambda x: x.wifi_24),
    DescricaoBinaria(key="wifi_5", translation_key="wifi_5", valor=lambda x: x.wifi_5),
    DescricaoBinaria(
        key="atualizacao",
        translation_key="atualizacao",
        device_class=BinarySensorDeviceClass.UPDATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda x: x.sistema.atualizacao,
        atributos=lambda x: {
            "versao_instalada": x.sistema.versao,
            "versao_nova": x.sistema.versao_nova,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HuaweiAx2sEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os sensores binários."""
    async_add_entities(SensorBinario(entry.runtime_data, d) for d in DESCRICOES)


class SensorBinario(EntidadeRoteador, BinarySensorEntity):
    """Estado de ligado e desligado lido do roteador."""

    entity_description: DescricaoBinaria

    def __init__(self, coletor: Coletor, descricao: DescricaoBinaria) -> None:
        super().__init__(coletor, descricao.key)
        self.entity_description = descricao

    @property
    def is_on(self) -> bool:
        """Valor da última leitura."""
        return self.entity_description.valor(self.coordinator.data.leitura)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Detalhes da última leitura."""
        if (atributos := self.entity_description.atributos) is None:
            return None
        return atributos(self.coordinator.data.leitura)
