"""Integração dentro do Home Assistant."""

from datetime import timedelta
import json
from pathlib import Path

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.huawei_ax2s import binary_sensor, sensor
from custom_components.huawei_ax2s.const import DOMAIN
from custom_components.huawei_ax2s.diagnostics import async_get_config_entry_diagnostics

from .roteador_falso import aparelho

MAC = "02:00:00:aa:bb:cc"
PC, CELULAR, LAMPADA = (f"02:00:00:00:00:{f}" for f in ("43", "54", "55"))


def _estado(hass, plataforma, chave):
    ident = er.async_get(hass).async_get_entity_id(plataforma, DOMAIN, f"{MAC}_{chave}")
    assert ident, chave
    return hass.states.get(ident)


async def _passa(hass, freezer, vezes=1) -> None:
    for _ in range(vezes):
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
async def carregada(hass, entrada, servidor):
    assert await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    yield entrada
    if entrada.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(entrada.entry_id)


async def test_entidades(hass, carregada) -> None:
    esperado = {
        "meio": "5g", "sinal": "-45", "canal": "149", "aparelhos": "4", "aparelhos_cabo": "1",
        "aparelhos_24": "2", "aparelhos_5": "1", "coleta": "ativa",
        f"sinal_{CELULAR}": "-40", f"sinal_{LAMPADA}": STATE_UNKNOWN,
    }  # fmt: skip
    assert {k: _estado(hass, "sensor", k).state for k in esperado} == esperado
    assert len(_estado(hass, "sensor", "aparelhos").attributes["aparelhos"]) == 4
    ligados = {k: _estado(hass, "binary_sensor", k).state for k in ("ligacao", "wifi_24", "wifi_5")}
    assert ligados == {"ligacao": "on", "wifi_24": "on", "wifi_5": "off"}
    assert _estado(hass, "binary_sensor", "atualizacao").state == "off"


async def test_trafego_em_gib(hass, carregada) -> None:
    baixado = _estado(hass, "sensor", f"baixado_{PC}")
    assert baixado.attributes["unit_of_measurement"] == "GiB"
    assert float(baixado.state) == pytest.approx(46145499 / 1024**2)
    assert float(_estado(hass, "sensor", f"enviado_{PC}").state) == pytest.approx(6162869 / 1024**2)


async def test_aparelho_no_cabo_nao_tem_sinal(hass, carregada) -> None:
    registro = er.async_get(hass)
    assert registro.async_get_entity_id("sensor", DOMAIN, f"{MAC}_sinal_{PC}") is None


async def test_nomes_dos_aparelhos(hass, entrada, servidor, caplog) -> None:
    registro = dr.async_get(hass)
    for dominio, nome in (("uma", "Modelo XYZ"), ("outra", "Fabricante")):
        dona = MockConfigEntry(domain=dominio)
        dona.add_to_hass(hass)
        conhecido = registro.async_get_or_create(
            config_entry_id=dona.entry_id,
            connections={(dr.CONNECTION_NETWORK_MAC, CELULAR)},
            name=nome,
        )
    registro.async_update_device(conhecido.id, name_by_user="Celular da casa")
    assert await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    nomes = {
        mac: _estado(hass, "sensor", f"baixado_{mac}").attributes["friendly_name"]
        for mac in (PC, CELULAR, LAMPADA)
    }
    assert nomes[PC].endswith("PC_TESTE")
    assert nomes[CELULAR].endswith("Celular da casa")
    # As duas lâmpadas têm o mesmo nome; o fim do MAC as distingue.
    assert nomes[LAMPADA].endswith("lampada 00:55")
    assert "deprecated" not in caplog.text
    await hass.config_entries.async_unload(entrada.entry_id)


async def test_aparelho_sai_e_entra(hass, carregada, servidor, freezer) -> None:
    lista = servidor.respostas["system/HostInfo"]
    lista[1]["Active46"] = False
    lista.append(aparelho("60", "5GHz", staRssi=-50))
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", f"sinal_{CELULAR}").state == STATE_UNAVAILABLE
    assert _estado(hass, "sensor", "sinal_02:00:00:00:00:60").state == "-50"


async def test_uma_sessao_dura_varias_coletas(hass, carregada, servidor, freezer) -> None:
    await _passa(hass, freezer, 12)
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert servidor.logins == 1
    assert servidor.leituras >= 12


async def test_reinicio_do_roteador(hass, carregada, servidor, freezer) -> None:
    antes = carregada.runtime_data.data.ligado_desde
    servidor.sessoes.clear()
    servidor.respostas["system/deviceinfo"]["UpTime"] = 30
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert carregada.runtime_data.data.ligado_desde > antes


async def test_ligado_desde_nao_oscila(hass, carregada, servidor, freezer) -> None:
    antes = _estado(hass, "sensor", "ligado_desde").state
    servidor.respostas["system/deviceinfo"]["UpTime"] += 65
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", "ligado_desde").state == antes


@pytest.mark.parametrize("motivo", ["Too_Many_user", "Three_time_err"])
async def test_login_recusado_pausa(hass, carregada, servidor, freezer, motivo) -> None:
    servidor.sessoes.clear()
    servidor.recusa = motivo
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", "coleta").state == "pausada"
    assert _estado(hass, "sensor", "sinal").state == "-45"
    servidor.recusa = None
    await _passa(hass, freezer, 8)
    assert servidor.logins == 1
    await _passa(hass, freezer, 3)
    assert _estado(hass, "sensor", "coleta").state == "ativa"
    assert servidor.logins == 2


async def test_fora_do_ar_e_volta(hass, carregada, servidor, freezer) -> None:
    roteador = carregada.runtime_data.roteador
    base, roteador._base = roteador._base, "http://127.0.0.1:1"
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", "sinal").state == STATE_UNAVAILABLE
    roteador._base = base
    await _passa(hass, freezer)
    assert _estado(hass, "sensor", "sinal").state == "-45"


async def test_senha_trocada_pede_login_e_para(hass, carregada, servidor, freezer) -> None:
    servidor.sessoes.clear()
    servidor.senha = "nova"
    await _passa(hass, freezer, 14)
    assert servidor.erros == 1
    fluxo = hass.config_entries.flow.async_progress_by_handler(DOMAIN)[0]
    assert fluxo["step_id"] == "reauth_confirm"
    fim = await hass.config_entries.flow.async_configure(fluxo["flow_id"], {"password": "nova"})
    await hass.async_block_till_done()
    assert fim["reason"] == "reauth_successful"
    assert carregada.data[CONF_PASSWORD] == "nova"


async def test_descarregar_encerra_a_sessao(hass, carregada, servidor) -> None:
    assert await hass.config_entries.async_unload(carregada.entry_id)
    assert not any(s["logado"] for s in servidor.sessoes.values())


async def test_configuracao(hass, dados, servidor) -> None:
    fluxo = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    for endereco in ("   ", f"http://{servidor.endereco}/"):
        invalido = await hass.config_entries.flow.async_configure(
            fluxo["flow_id"], {**dados, CONF_HOST: endereco}
        )
        assert invalido["errors"] == {CONF_HOST: "invalid_host"}
    assert not servidor.sessoes
    errado = await hass.config_entries.flow.async_configure(
        fluxo["flow_id"], {**dados, "password": "errada"}
    )
    assert errado["errors"] == {"base": "invalid_auth"}
    certo = await hass.config_entries.flow.async_configure(
        fluxo["flow_id"], {**dados, CONF_HOST: f" {servidor.endereco} "}
    )
    await hass.async_block_till_done()
    assert certo["type"] is FlowResultType.CREATE_ENTRY
    assert certo["result"].unique_id == MAC
    assert certo["result"].data[CONF_HOST] == servidor.endereco
    await hass.config_entries.async_unload(certo["result"].entry_id)


async def test_reconfigurar(hass, carregada, dados) -> None:
    fluxo = await carregada.start_reconfigure_flow(hass)
    fim = await hass.config_entries.flow.async_configure(fluxo["flow_id"], dados)
    await hass.async_block_till_done()
    assert fim["reason"] == "reconfigure_successful"


async def test_diagnostico_nao_identifica(hass, carregada, dados, servidor) -> None:
    texto = json.dumps(await async_get_config_entry_diagnostics(hass, carregada))
    leitura = carregada.runtime_data.data.leitura
    segredos = [
        *dados.values(),
        leitura.sistema.mac,
        leitura.sistema.modelo,
        leitura.ligacao.rede_wifi,
        servidor.respostas["system/deviceinfo"]["SerialNumber"],
    ]
    for cliente in leitura.aparelhos.values():
        segredos.extend([cliente.mac, cliente.nome, cliente.ip])
    for segredo in filter(None, segredos):
        assert json.dumps(segredo) not in texto
    assert "-45" in texto


def test_traducoes_completas() -> None:
    pasta = Path(binary_sensor.__file__).parent / "translations"
    textos = {n: json.loads((pasta / f"{n}.json").read_text("utf-8")) for n in ("en", "pt-BR")}

    def chaves(no, prefixo=""):
        if not isinstance(no, dict):
            return {prefixo}
        return {c for k, v in no.items() for c in chaves(v, f"{prefixo}/{k}")}

    assert chaves(textos["en"]) == chaves(textos["pt-BR"])
    for descricoes, nome in (
        (sensor.DESCRICOES, "sensor"),
        (sensor.DESCRICOES_APARELHO, "sensor"),
        (binary_sensor.DESCRICOES, "binary_sensor"),
    ):
        for descricao in descricoes:
            assert descricao.translation_key in textos["pt-BR"]["entity"][nome]
