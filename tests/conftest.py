"""Ambiente comum dos testes."""

from aiohttp.test_utils import TestServer
from homeassistant.const import CONF_HOST, CONF_PASSWORD
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.huawei_ax2s.const import DOMAIN

from .roteador_falso import RoteadorFalso


@pytest.fixture(autouse=True)
def _integracao(enable_custom_integrations, socket_enabled):
    """Libera integrações próprias e a conexão com o roteador falso, em 127.0.0.1."""


@pytest.fixture
async def servidor(hass):
    """Roteador falso no ar, com o endereço dele."""
    roteador = RoteadorFalso()
    async with TestServer(roteador.app()) as no_ar:
        roteador.endereco = f"127.0.0.1:{no_ar.port}"
        yield roteador


@pytest.fixture
def dados(servidor):
    """Configuração correta."""
    return {CONF_HOST: servidor.endereco, CONF_PASSWORD: "senha"}


@pytest.fixture
async def entrada(hass, dados):
    """Integração configurada, ainda não carregada."""
    item = MockConfigEntry(
        domain=DOMAIN, data=dados, unique_id="02:00:00:aa:bb:cc", title="Roteador Huawei"
    )
    item.add_to_hass(hass)
    return item
