"""Integração Huawei AX2S: dados do roteador no Home Assistant."""

from __future__ import annotations

from aiohttp import DummyCookieJar
from homeassistant.const import CONF_HOST, CONF_PASSWORD, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .coordinator import Coletor, HuaweiAx2sEntry
from .roteador import Roteador

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: HuaweiAx2sEntry) -> bool:
    """Abre a sessão no roteador e cria as entidades."""
    roteador = Roteador(
        async_create_clientsession(hass, cookie_jar=DummyCookieJar()),
        entry.data[CONF_HOST],
        entry.data[CONF_PASSWORD],
    )
    coletor = Coletor(hass, entry, roteador)
    try:
        await coletor.async_config_entry_first_refresh()
    except BaseException:
        await roteador.sai()
        raise
    entry.runtime_data = coletor

    async def _ao_desligar(_: Event) -> None:
        await roteador.sai()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _ao_desligar))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HuaweiAx2sEntry) -> bool:
    """Remove as entidades e encerra a sessão."""
    if descarregou := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.roteador.sai()
    return descarregou
