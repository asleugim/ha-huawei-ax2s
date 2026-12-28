"""Cliente somente leitura do roteador Huawei WiFi AX2S. Não depende do Home Assistant."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import secrets
from typing import Any

import aiohttp

# A tela do roteador só pede a senha: o usuário é sempre este.
_USUARIO = "admin"
_REDES = {"LAN": "cabo", "2.4GHz": "2.4G", "5GHz": "5G"}
_LIGACOES = {"Ethernet": "cabo", "Wireless_2.4G": "2.4G", "Wireless_5G": "5G"}
_VERSAO_NOVA = 18


class ErroRoteador(Exception):
    """Falha ao falar com o roteador."""


class ErroConexao(ErroRoteador):
    """O roteador não respondeu."""


class RespostaInvalida(ErroRoteador):
    """O roteador respondeu em um formato desconhecido."""


class SessaoPerdida(ErroRoteador):
    """O roteador encerrou a sessão."""


class SenhaRecusada(ErroRoteador):
    """Senha incorreta."""


class LoginBloqueado(ErroRoteador):
    """O roteador bloqueou o login por excesso de tentativas."""


class RoteadorOcupado(ErroRoteador):
    """O roteador atingiu o limite de usuários na página dele."""


@dataclass(frozen=True, slots=True)
class Sistema:
    """Identificação do roteador."""

    modelo: str
    versao: str
    hardware: str
    mac: str
    ligado_ha: int
    atualizacao: bool
    versao_nova: str | None


@dataclass(frozen=True, slots=True)
class Ligacao:
    """Caminho entre este roteador e o modem.

    `meio` é "cabo", "2.4G", "5G" ou "misto". `sinal` e `canal` só existem no Wi-Fi.
    """

    conectada: bool
    meio: str | None
    rede_wifi: str | None
    sinal: int | None
    canal: int | None


@dataclass(frozen=True, slots=True)
class Aparelho:
    """Aparelho conectado agora. `rede` é "cabo", "2.4G" ou "5G".

    `baixado_kib` e `enviado_kib` são do ponto de vista do aparelho.
    """

    mac: str
    nome: str | None
    ip: str | None
    rede: str
    porta: str | None
    sinal: int | None
    padrao: str | None
    velocidade_mbps: int | None
    baixado_kib: int | None
    enviado_kib: int | None


@dataclass(frozen=True, slots=True)
class Leitura:
    """Tudo o que o roteador informou em uma coleta."""

    sistema: Sistema
    ligacao: Ligacao
    wifi_24: bool
    wifi_5: bool
    aparelhos: dict[str, Aparelho]


def _formato(texto: str) -> str:
    """Mostra o começo de uma resposta sem revelar o conteúdo, para o registro de erros."""
    return re.sub(r"\d", "9", re.sub(r"[^\W\d_]", "a", texto[:160]))


def _inteiro(valor: Any) -> int | None:
    try:
        return int(float(str(valor).strip()))
    except ValueError:
        return None


def _medida(valor: Any) -> int | None:
    """Sinal, canal ou velocidade. O roteador manda zero quando não mediu."""
    return _inteiro(valor) or None


def _mac(valor: Any) -> str | None:
    digitos = re.sub(r"[^0-9a-f]", "", str(valor or "").lower())
    if len(digitos) != 12:
        return None
    return ":".join(digitos[i : i + 2] for i in range(0, 12, 2))


def _preenchido(valor: Any) -> str | None:
    return str(valor or "").strip() or None


def _hmac(chave: bytes, mensagem: bytes) -> bytes:
    return hmac.new(chave, mensagem, hashlib.sha256).digest()


def provas(
    senha: str, sal: str, iteracoes: int, nonce: str, nonce_servidor: str
) -> tuple[str, str]:
    """Devolve a prova que o cliente envia e a que o roteador deve apresentar de volta.

    É um SCRAM em que a Huawei trocou a ordem de chave e mensagem dos HMAC.
    """
    mensagem = f"{nonce},{nonce_servidor},{nonce_servidor}".encode()
    salgada = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), iteracoes)
    chave = _hmac(b"Client Key", salgada)
    assinatura = _hmac(mensagem, hashlib.sha256(chave).digest())
    cliente = bytes(a ^ b for a, b in zip(chave, assinatura, strict=True))
    return cliente.hex(), _hmac(mensagem, _hmac(b"Server Key", salgada)).hex()


def le_ligacao(resumo: dict[str, Any], detalhe: dict[str, Any]) -> Ligacao:
    """Junta o meio da ligação com o modem e os dados do Wi-Fi usado nela."""
    tipo = _preenchido(resumo.get("ConnType"))
    meio = _LIGACOES.get(tipo, "misto") if tipo else None
    conectada = resumo.get("ConnState") == "Connected"
    no_wifi = conectada and meio not in (None, "cabo")
    return Ligacao(
        conectada=conectada,
        meio=meio if conectada else None,
        rede_wifi=_preenchido(detalhe.get("ssid")) if no_wifi else None,
        sinal=_medida(detalhe.get("signal")) if no_wifi else None,
        canal=_medida(detalhe.get("channel")) if no_wifi else None,
    )


def le_aparelhos(lista: list[dict[str, Any]]) -> dict[str, Aparelho]:
    """Lê os aparelhos conectados, deixando de fora os que o roteador só lembra."""
    if not lista:
        # O roteador lembra aparelhos antigos, então lista vazia é falha e não casa vazia.
        raise RespostaInvalida("o roteador não listou os aparelhos")
    aparelhos: dict[str, Aparelho] = {}
    for item in lista:
        mac = _mac(item.get("MACAddress"))
        if mac is None or not item.get("Active46"):
            continue
        tipo = str(item.get("InterfaceType", ""))
        rede = _REDES.get(tipo)
        if rede is None:
            raise RespostaInvalida("HostInfo: tipo de ligação desconhecido")
        no_cabo = rede == "cabo"
        aparelhos[mac] = Aparelho(
            mac=mac,
            nome=_preenchido(item.get("ActualName")) or _preenchido(item.get("HostName")),
            ip=_preenchido(item.get("IPAddress")),
            rede=rede,
            porta=_preenchido(item.get("Layer2Interface")) if no_cabo else None,
            sinal=None if no_cabo else _medida(item.get("staRssi")),
            padrao=None if no_cabo else _preenchido(item.get("phyMode")),
            velocidade_mbps=_medida(item.get("rate")),
            baixado_kib=_inteiro(item.get("RxKBytes")),
            enviado_kib=_inteiro(item.get("TxKBytes")),
        )
    return aparelhos


class Roteador:
    """Uma sessão no roteador."""

    def __init__(self, http: aiohttp.ClientSession, host: str, senha: str) -> None:
        self._http = http
        self._base = f"http://{host}"
        self._senha = senha
        self._cookie: str | None = None
        self._csrf: dict[str, str] = {}
        self._logado = False
        self._trava = asyncio.Lock()

    async def _requisita(
        self, caminho: str, corpo: dict[str, Any] | None = None
    ) -> tuple[int, str]:
        cabecalhos = {"X-Requested-With": "XMLHttpRequest", "_ResponseFormat": "JSON"}
        if self._cookie:
            cabecalhos["Cookie"] = self._cookie
        if corpo is not None:
            cabecalhos["Content-Type"] = "application/json; charset=utf-8"
        try:
            async with self._http.request(
                "GET" if corpo is None else "POST",
                self._base + caminho,
                data=None if corpo is None else json.dumps(corpo),
                headers=cabecalhos,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resposta:
                texto = (await resposta.read()).decode("utf-8-sig", "replace")
                for cookie in resposta.headers.getall("Set-Cookie", []):
                    if achado := re.match(r"SessionID\w*=[^;]+", cookie):
                        self._cookie = achado[0]
                return resposta.status, texto
        except (aiohttp.ClientError, TimeoutError) as erro:
            raise ErroConexao(f"{caminho}: {type(erro).__name__}") from erro

    def _json(self, caminho: str, texto: str, tipo: type) -> Any:
        try:
            dados = json.loads(texto)
        except ValueError:
            dados = None
        if not isinstance(dados, tipo):
            raise RespostaInvalida(
                f"{caminho}: resposta inesperada, no formato {_formato(texto)!r}"
            )
        if isinstance(dados, dict) and dados.get("csrf_param") and dados.get("csrf_token"):
            # Cada resposta com um par novo invalida o anterior.
            self._csrf = {k: dados[k] for k in ("csrf_param", "csrf_token")}
        return dados

    async def _le(self, consulta: str, tipo: type = dict) -> Any:
        """Lê uma consulta que exige sessão."""
        caminho = f"/api/{consulta}"
        status, texto = await self._requisita(caminho)
        if status == 404:
            # O roteador responde 404 tanto para sessão encerrada quanto para consulta que não
            # existe. O sinal de presença existe sempre, e por isso desfaz a dúvida.
            if (await self._requisita("/api/system/heartbeat"))[0] == 404:
                self._logado = False
                raise SessaoPerdida(caminho)
            raise RespostaInvalida(f"{caminho}: consulta não existe neste roteador")
        if status != 200:
            raise RespostaInvalida(f"{caminho}: HTTP {status}")
        return self._json(caminho, texto, tipo)

    async def _envia(self, consulta: str, dados: dict[str, Any] | None = None) -> dict[str, Any]:
        caminho = f"/api/{consulta}"
        # Um par csrf vencido vem com `errcode` e o par novo. A tela do roteador também repete.
        for _ in range(2):
            corpo: dict[str, Any] = {"csrf": self._csrf}
            if dados is not None:
                corpo["data"] = dados
            status, texto = await self._requisita(caminho, corpo)
            if status != 200:
                raise RespostaInvalida(f"{caminho}: HTTP {status}")
            resposta = self._json(caminho, texto, dict)
            if not resposta.get("errcode"):
                break
        else:
            raise RespostaInvalida(f"{caminho}: o roteador recusou o token da página")
        if resposta.get("err", 0) == 0:
            return resposta
        motivo = str(resposta.get("errorCategory", ""))
        if motivo == "user_pass_err":
            raise SenhaRecusada
        if motivo.startswith("Three_time_err"):
            raise LoginBloqueado
        if motivo == "Too_Many_user":
            raise RoteadorOcupado
        raise RespostaInvalida(f"{caminho}: motivo de recusa desconhecido")

    async def _entra(self) -> None:
        self._cookie, self._csrf = None, {}
        _, pagina = await self._requisita("/html/index.html")
        self._csrf = dict(
            re.findall(r'<meta name="(csrf_param|csrf_token)" content="([^"]+)"', pagina)
        )
        if len(self._csrf) != 2 or not self._cookie:
            raise RespostaInvalida("não parece ser o roteador Huawei")

        nonce = secrets.token_hex(32)
        desafio = await self._envia(
            "system/user_login_nonce", {"username": _USUARIO, "firstnonce": nonce}
        )
        try:
            final = desafio["servernonce"]
            prova, esperada = provas(
                self._senha, desafio["salt"], int(desafio["iterations"]), nonce, final
            )
        except (KeyError, TypeError, ValueError) as erro:
            raise RespostaInvalida("user_login_nonce: desafio incompleto") from erro
        resposta = await self._envia(
            "system/user_login_proof", {"clientproof": prova, "finalnonce": final}
        )
        if resposta.get("serversignature") != esperada:
            raise RespostaInvalida("o roteador não provou que conhece a senha")
        self._logado = True

    async def le(self) -> Leitura:
        """Faz uma coleta completa, entrando no roteador se for preciso."""
        async with self._trava:
            if self._logado:
                try:
                    return await self._coleta()
                except SessaoPerdida:
                    # O roteador reiniciou ou a sessão venceu.
                    pass
            await self._entra()
            return await self._coleta()

    async def _coleta(self) -> Leitura:
        aparelhos = le_aparelhos(await self._le("system/HostInfo", list))
        info = await self._le("system/deviceinfo")
        versao = await self._le("system/onlinestate")
        radios = await self._le("ntwk/wlanradio")
        ligacao = le_ligacao(
            await self._le("ntwk/hilinkwaninfo"), await self._le("ntwk/repeaterstate")
        )
        mac = _mac(versao.get("DevId"))
        ligado_ha = _inteiro(info.get("UpTime"))
        if mac is None or ligado_ha is None:
            raise RespostaInvalida("o roteador não informou o MAC ou o tempo ligado")
        nova = versao.get("UpdateState") == _VERSAO_NOVA
        return Leitura(
            sistema=Sistema(
                modelo=_preenchido(info.get("FriendlyName")) or "WiFi AX2S",
                versao=_preenchido(versao.get("CurrentVersion")) or "",
                hardware=_preenchido((info.get("custinfo") or {}).get("CustDeviceName")) or "",
                mac=mac,
                ligado_ha=ligado_ha,
                atualizacao=nova,
                versao_nova=_preenchido(versao.get("Version")) if nova else None,
            ),
            ligacao=ligacao,
            wifi_24=radios.get("Enable2G") is True,
            wifi_5=radios.get("Enable5G") is True,
            aparelhos=aparelhos,
        )

    async def sai(self) -> None:
        """Encerra a sessão, para não ocupar a vaga de quem quiser abrir a página."""
        async with self._trava:
            if not self._logado:
                return
            try:
                await self._envia("system/user_logout")
            except ErroRoteador:
                pass
            finally:
                self._logado, self._cookie = False, None
