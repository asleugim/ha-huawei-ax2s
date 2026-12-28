"""Cliente do roteador."""

from aiohttp import ClientSession, DummyCookieJar
import pytest

from custom_components.huawei_ax2s.roteador import (
    ErroConexao,
    LoginBloqueado,
    RespostaInvalida,
    Roteador,
    RoteadorOcupado,
    SenhaRecusada,
    SessaoPerdida,
    le_ligacao,
    provas,
)


@pytest.fixture
async def roteador(servidor):
    async with ClientSession(cookie_jar=DummyCookieJar()) as http:
        yield Roteador(http, servidor.endereco, "senha")


def test_prova_igual_a_da_pagina_do_roteador() -> None:
    """Valores gerados pelo cat_enc.js do próprio AX2S, em 23/12/2026."""
    nonce = "aa" * 32
    assert provas(
        "senha-Ção 1", "00112233445566778899aabbccddeeff" * 2, 100, nonce, nonce + "bb" * 32
    ) == (
        "4b858c0bf7713d31b2f80e0e2101646a6db585105b8adb981b380bf00b36c2d0",
        "b69bab2c498deac0bdd1977af9673ac3bb5054596e9f1852d828840aba2beb66",
    )


async def test_leitura_completa(roteador) -> None:
    leitura = await roteador.le()
    sistema = leitura.sistema
    assert (sistema.mac, sistema.ligado_ha) == ("02:00:00:aa:bb:cc", 218488)
    assert (sistema.modelo, sistema.hardware) == ("HUAWEI WiFi AX2S", "WS7000-42")
    assert not sistema.atualizacao
    ligacao = leitura.ligacao
    assert (ligacao.conectada, ligacao.meio, ligacao.rede_wifi) == (True, "5G", "RedeTeste")
    assert (ligacao.sinal, ligacao.canal) == (-45, 149)
    assert (leitura.wifi_24, leitura.wifi_5) == (True, False)


async def test_aparelhos(roteador) -> None:
    aparelhos = (await roteador.le()).aparelhos
    assert len(aparelhos) == 4
    pc = aparelhos["02:00:00:00:00:43"]
    assert (pc.nome, pc.rede, pc.porta, pc.sinal) == ("PC_TESTE", "cabo", "LAN1", None)
    assert (pc.velocidade_mbps, pc.baixado_kib, pc.enviado_kib) == (1000, 46145499, 6162869)
    celular = aparelhos["02:00:00:00:00:54"]
    assert (celular.rede, celular.porta, celular.sinal) == ("5G", None, -40)
    assert (celular.padrao, celular.nome) == ("802.11ax", None)
    # A lâmpada parada vem com zero no sinal e na velocidade: é falta de medida.
    lampada = aparelhos["02:00:00:00:00:55"]
    assert (lampada.sinal, lampada.velocidade_mbps) == (None, None)


@pytest.mark.parametrize(
    ("resumo", "meio", "sinal"),
    [
        ({"ConnType": "Ethernet", "ConnState": "Connected"}, "cabo", None),
        ({"ConnType": "Wireless_2.4G", "ConnState": "Connected"}, "2.4G", -45),
        ({"ConnType": "Ethernet|Wireless_5G", "ConnState": "Connected"}, "misto", -45),
        ({"ConnType": "Wireless_5G", "ConnState": "Disconnected"}, None, None),
        ({}, None, None),
    ],
)
def test_ligacao(resumo, meio, sinal) -> None:
    ligacao = le_ligacao(resumo, {"signal": -45, "channel": 149, "ssid": "x"})
    assert (ligacao.meio, ligacao.sinal) == (meio, sinal)


async def test_versao_nova(roteador, servidor) -> None:
    servidor.respostas["system/onlinestate"] |= {"UpdateState": 18, "Version": "9.9"}
    sistema = (await roteador.le()).sistema
    assert (sistema.atualizacao, sistema.versao_nova) == (True, "9.9")


async def test_reaproveita_a_sessao(roteador, servidor) -> None:
    for _ in range(3):
        await roteador.le()
    assert servidor.logins == 1


async def test_convive_com_outra_sessao(roteador, servidor) -> None:
    await roteador.le()
    async with ClientSession(cookie_jar=DummyCookieJar()) as http:
        outro = Roteador(http, servidor.endereco, "senha")
        await outro.le()
        await outro.sai()
    await roteador.le()
    assert servidor.logins == 2


async def test_sessao_vencida_entra_de_novo(roteador, servidor) -> None:
    await roteador.le()
    servidor.sessoes.clear()
    await roteador.le()
    assert servidor.logins == 2


async def test_sessao_que_nao_se_sustenta(roteador, servidor) -> None:
    servidor.trocas = {"system/HostInfo": (404, ""), "system/heartbeat": (404, "")}
    with pytest.raises(SessaoPerdida):
        await roteador.le()
    assert servidor.logins == 1


async def test_consulta_inexistente_nao_parece_sessao_perdida(roteador, servidor) -> None:
    servidor.trocas = {"ntwk/wlanradio": (404, "")}
    with pytest.raises(RespostaInvalida, match="wlanradio"):
        await roteador.le()


async def test_csrf_vencido_repete(roteador, servidor) -> None:
    servidor.csrf_vencido = 1
    await roteador.le()
    servidor.csrf_vencido = 1
    await roteador.sai()
    assert not any(s["logado"] for s in servidor.sessoes.values())


async def test_senha_errada(servidor) -> None:
    async with ClientSession(cookie_jar=DummyCookieJar()) as http:
        with pytest.raises(SenhaRecusada):
            await Roteador(http, servidor.endereco, "outra").le()
    assert servidor.erros == 1


@pytest.mark.parametrize(
    ("motivo", "erro"),
    [
        ("Three_time_err", LoginBloqueado),
        ("Three_time_err_multi", LoginBloqueado),
        ("Too_Many_user", RoteadorOcupado),
        ("novidade", RespostaInvalida),
    ],
)
async def test_login_recusado(roteador, servidor, motivo, erro) -> None:
    servidor.recusa = motivo
    with pytest.raises(erro):
        await roteador.le()


async def test_roteador_que_nao_conhece_a_senha(roteador, servidor) -> None:
    servidor.falsario = True
    with pytest.raises(RespostaInvalida, match="provou"):
        await roteador.le()


@pytest.mark.parametrize("texto", ["", "[]", "{}", "<html>Casa 123</html>"])
async def test_lista_de_aparelhos_invalida(roteador, servidor, texto) -> None:
    servidor.trocas = {"system/HostInfo": (200, texto)}
    with pytest.raises(RespostaInvalida) as erro:
        await roteador.le()
    assert "Casa" not in str(erro.value)


async def test_fora_do_ar() -> None:
    async with ClientSession(cookie_jar=DummyCookieJar()) as http:
        with pytest.raises(ErroConexao):
            await Roteador(http, "127.0.0.1:1", "senha").le()


async def test_endereco_de_outra_coisa(roteador, servidor, monkeypatch) -> None:
    monkeypatch.setattr(servidor, "_token", lambda sessao: {})
    with pytest.raises(RespostaInvalida, match="não parece"):
        await roteador.le()


@pytest.mark.parametrize("origem", ["login", "aparelho"])
async def test_erro_nao_reproduz_dados_do_roteador(roteador, servidor, origem) -> None:
    dado = "NomePrivadoDeTeste"
    if origem == "login":
        servidor.recusa = dado
    else:
        servidor.respostas["system/HostInfo"][0]["InterfaceType"] = dado
    with pytest.raises(RespostaInvalida) as erro:
        await roteador.le()
    assert dado not in str(erro.value)
