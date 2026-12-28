"""Sensores do roteador e dos aparelhos ligados a ele."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfInformation,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Coletor, Dados, HuaweiAx2sEntry
from .entity import EntidadeRoteador
from .roteador import Aparelho


@dataclass(frozen=True, kw_only=True)
class DescricaoSensor(SensorEntityDescription):
    """Descrição com as funções que extraem valor e atributos."""

    valor: Callable[[Dados], int | str | datetime | None]
    atributos: Callable[[Dados], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class DescricaoAparelho(SensorEntityDescription):
    """Medida de um aparelho."""

    valor: Callable[[Aparelho], int | None]
    so_wifi: bool = False


def _conta(rede: str) -> Callable[[Dados], int]:
    return lambda d: sum(a.rede == rede for a in d.leitura.aparelhos.values())


def _lista(dados: Dados) -> dict[str, Any]:
    return {
        "aparelhos": [
            asdict(a) for a in sorted(dados.leitura.aparelhos.values(), key=lambda a: a.mac)
        ]
    }


DESCRICOES = (
    DescricaoSensor(
        key="meio",
        translation_key="meio",
        device_class=SensorDeviceClass.ENUM,
        options=["cabo", "2_4g", "5g", "misto"],
        valor=lambda d: (
            d.leitura.ligacao.meio.lower().replace(".", "_") if d.leitura.ligacao.meio else None
        ),
    ),
    DescricaoSensor(
        key="sinal",
        translation_key="sinal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        valor=lambda d: d.leitura.ligacao.sinal,
    ),
    DescricaoSensor(
        key="canal",
        translation_key="canal",
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.leitura.ligacao.canal,
    ),
    DescricaoSensor(
        key="ligado_desde",
        translation_key="ligado_desde",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: d.ligado_desde,
    ),
    DescricaoSensor(
        key="aparelhos",
        translation_key="aparelhos",
        state_class=SensorStateClass.MEASUREMENT,
        valor=lambda d: len(d.leitura.aparelhos),
        atributos=_lista,
    ),
    DescricaoSensor(
        key="aparelhos_cabo",
        translation_key="aparelhos_cabo",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("cabo"),
    ),
    DescricaoSensor(
        key="aparelhos_24",
        translation_key="aparelhos_24",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("2.4G"),
    ),
    DescricaoSensor(
        key="aparelhos_5",
        translation_key="aparelhos_5",
        state_class=SensorStateClass.MEASUREMENT,
        valor=_conta("5G"),
    ),
    DescricaoSensor(
        key="coleta",
        translation_key="coleta",
        device_class=SensorDeviceClass.ENUM,
        options=["ativa", "pausada"],
        entity_category=EntityCategory.DIAGNOSTIC,
        valor=lambda d: "pausada" if d.pausada else "ativa",
        atributos=lambda d: {"ultima_leitura": d.lida_em},
    ),
)

_TRAFEGO = {
    "device_class": SensorDeviceClass.DATA_SIZE,
    "native_unit_of_measurement": UnitOfInformation.KIBIBYTES,
    "suggested_unit_of_measurement": UnitOfInformation.GIBIBYTES,
    "suggested_display_precision": 2,
    # O contador volta a zero quando o roteador reinicia.
    "state_class": SensorStateClass.TOTAL_INCREASING,
}

DESCRICOES_APARELHO = (
    DescricaoAparelho(
        key="sinal",
        translation_key="sinal_aparelho",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        so_wifi=True,
        valor=lambda a: a.sinal,
    ),
    DescricaoAparelho(
        key="baixado",
        translation_key="baixado_aparelho",
        valor=lambda a: a.baixado_kib,
        **_TRAFEGO,
    ),
    DescricaoAparelho(
        key="enviado",
        translation_key="enviado_aparelho",
        valor=lambda a: a.enviado_kib,
        **_TRAFEGO,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HuaweiAx2sEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os sensores do roteador e os de cada aparelho visto nele."""
    coletor = entry.runtime_data
    async_add_entities(SensorRoteador(coletor, d) for d in DESCRICOES)
    vistos: set[tuple[str, str]] = set()

    @callback
    def _novos() -> None:
        aparelhos = coletor.data.leitura.aparelhos
        novos = [
            (a, d)
            for a in aparelhos.values()
            for d in DESCRICOES_APARELHO
            if (a.mac, d.key) not in vistos and not (d.so_wifi and a.rede == "cabo")
        ]
        if not novos:
            return
        vistos.update((a.mac, d.key) for a, d in novos)
        nomes = {mac: _nome(hass, a) for mac, a in aparelhos.items()}
        repetidos = {n for n in nomes.values() if list(nomes.values()).count(n) > 1}
        async_add_entities(
            SensorAparelho(
                coletor,
                a,
                d,
                # Lâmpadas e tomadas costumam se apresentar todas com o mesmo nome.
                f"{nomes[a.mac]} {a.mac[-5:]}" if nomes[a.mac] in repetidos else nomes[a.mac],
            )
            for a, d in novos
        )

    _novos()
    entry.async_on_unload(coletor.async_add_listener(_novos))


def _nome(hass: HomeAssistant, aparelho: Aparelho) -> str:
    # Como repetidor, este roteador raramente sabe o nome dos aparelhos. O Home Assistant sabe
    # o daqueles que têm integração própria.
    conhecidos = dr.async_get(hass).async_get_devices(
        connections={(dr.CONNECTION_NETWORK_MAC, aparelho.mac)}
    )
    # O mesmo aparelho pode vir de várias integrações; vale antes o nome que o dono deu.
    nomes = [c.name_by_user for c in conhecidos] + [c.name for c in conhecidos]
    return next(filter(None, nomes), None) or aparelho.nome or aparelho.mac


class SensorRoteador(EntidadeRoteador, SensorEntity):
    """Valor lido do roteador."""

    entity_description: DescricaoSensor
    # Mudam a cada minuto e encheriam o banco do histórico sem utilidade.
    _unrecorded_attributes = frozenset({"aparelhos", "ultima_leitura"})

    def __init__(self, coletor: Coletor, descricao: DescricaoSensor) -> None:
        super().__init__(coletor, descricao.key)
        self.entity_description = descricao

    @property
    def native_value(self) -> int | str | datetime | None:
        """Valor da última leitura."""
        return self.entity_description.valor(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Detalhes da última leitura."""
        if (atributos := self.entity_description.atributos) is None:
            return None
        return atributos(self.coordinator.data)


class SensorAparelho(EntidadeRoteador, SensorEntity):
    """Medida de um aparelho ligado a este roteador."""

    entity_description: DescricaoAparelho
    _unrecorded_attributes = frozenset({"ip", "padrao", "velocidade_mbps"})

    def __init__(
        self, coletor: Coletor, aparelho: Aparelho, descricao: DescricaoAparelho, nome: str
    ) -> None:
        super().__init__(coletor, f"{descricao.key}_{aparelho.mac}")
        self.entity_description = descricao
        self._mac = aparelho.mac
        self._attr_translation_placeholders = {"aparelho": nome}

    @property
    def _aparelho(self) -> Aparelho | None:
        return self.coordinator.data.leitura.aparelhos.get(self._mac)

    @property
    def available(self) -> bool:
        """Só existe medida enquanto o aparelho está ligado a este roteador."""
        return super().available and self._aparelho is not None

    @property
    def native_value(self) -> int | None:
        """Valor da última leitura."""
        return self.entity_description.valor(self._aparelho) if self._aparelho else None

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Rede, porta e velocidade."""
        if (aparelho := self._aparelho) is None:
            return None
        return {
            "mac": aparelho.mac,
            "ip": aparelho.ip,
            "rede": aparelho.rede,
            "porta": aparelho.porta,
            "padrao": aparelho.padrao,
            "velocidade_mbps": aparelho.velocidade_mbps,
        }
