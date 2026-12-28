"""Servidor que imita o AX2S: csrf por resposta, SCRAM, várias sessões e bloqueio."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets

from aiohttp import web

SAL = "00112233445566778899aabbccddeeff" * 2


def _hmac(chave: bytes, texto: bytes) -> bytes:
    return hmac.new(chave, texto, hashlib.sha256).digest()


def aparelho(final: str, interface: str, **campos) -> dict:
    return {
        "MACAddress": f"02:00:00:00:00:{final}",
        "IPAddress": f"198.51.100.{int(final, 16)}",
        "Active": True,
        "Active46": True,
        "ActualName": "",
        "HostName": "",
        "InterfaceType": interface,
        "Layer2Interface": "SSID5",
        "rate": 0,
        "rssi": 0,
        "staRssi": 0,
        "phyMode": "",
        "TxKBytes": "0",
        "RxKBytes": "0",
        **campos,
    }


class RoteadorFalso:
    """Estado do roteador. Os testes mudam os atributos para montar cada situação."""

    def __init__(self) -> None:
        self.senha = "senha"
        self.erros = 0
        self.recusa: str | None = None
        self.logins = 0
        self.leituras = 0
        self.sessoes: dict[str, dict] = {}
        self.csrf_vencido = 0
        self.falsario = False
        self.trocas: dict[str, tuple[int, str]] = {}
        self.respostas = {
            "system/heartbeat": {"interval": "5000"},
            "system/deviceinfo": {
                "UpTime": 218488,
                "FriendlyName": "HUAWEI WiFi AX2S",
                "SerialNumber": "numero-de-serie",
                "custinfo": {"CustDeviceName": "WS7000-42"},
            },
            "system/onlinestate": {
                "CurrentVersion": "2.1.0.221(SP3C947)",
                "Version": "2.1.0.221(SP3C947)",
                "UpdateState": 16,
                "DevId": "020000AABBCC",
            },
            "ntwk/wlanradio": {"Enable2G": True, "Enable5G": False},
            "ntwk/hilinkwaninfo": {"ConnType": "Wireless_5G", "ConnState": "Connected"},
            "ntwk/repeaterstate": {"ssid": "RedeTeste", "signal": -45, "channel": 149},
            "system/HostInfo": [
                aparelho(
                    "43", "LAN", HostName="PC_TESTE", Layer2Interface="LAN1", rate=1000,
                    TxKBytes="6162869", RxKBytes="46145499",
                ),
                aparelho(
                    "54", "5GHz", rate=1201, rssi=60, staRssi=-40, phyMode="802.11ax",
                    TxKBytes="550845", RxKBytes="5269819",
                ),
                aparelho("55", "2.4GHz", ActualName="lampada"),
                aparelho("56", "2.4GHz", ActualName="lampada", rate=6, staRssi=-57),
                aparelho("57", "2.4GHz", Active46=False, Active=False),
            ],
        }  # fmt: skip

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_route("*", "/{caminho:.*}", self._responde)
        return app

    def _sessao(self, pedido: web.Request) -> dict | None:
        nome, _, valor = pedido.headers.get("Cookie", "").partition("=")
        return self.sessoes.get(valor) if nome == "SessionID_R3" else None

    @staticmethod
    def _token(sessao: dict) -> dict:
        sessao["csrf"] = {
            "csrf_param": secrets.token_hex(16),
            "csrf_token": secrets.token_hex(16),
        }
        return sessao["csrf"]

    async def _responde(self, pedido: web.Request) -> web.Response:
        caminho = pedido.match_info["caminho"]
        if caminho == "html/index.html":
            valor = secrets.token_hex(16)
            self.sessoes[valor] = sessao = {"logado": False}
            token = self._token(sessao)
            metas = "".join(f'<meta name="{k}" content="{v}"/>\n' for k, v in token.items())
            resposta = web.Response(text=f"<html>{metas}</html>", content_type="text/html")
            resposta.headers["Set-Cookie"] = f"SessionID_R3={valor}; path=/; HttpOnly;"
            return resposta
        sessao = self._sessao(pedido)
        consulta = caminho.removeprefix("api/")
        if pedido.method == "POST":
            assert sessao is not None
            return web.json_response(
                self._recebe(consulta, sessao, json.loads(await pedido.text()))
            )
        assert pedido.method == "GET"
        if consulta in self.trocas:
            status, texto = self.trocas[consulta]
            return web.Response(status=status, text=texto)
        publico = consulta == "system/deviceinfo"
        if consulta not in self.respostas or not (publico or (sessao and sessao["logado"])):
            return web.Response(status=404)
        dados = self.respostas[consulta]
        if publico:
            self.leituras += 1
            dados = {**dados, **(self._token(sessao) if sessao else {})}
        return web.json_response(dados)

    def _recebe(self, consulta: str, sessao: dict, corpo: dict) -> dict:
        if self.csrf_vencido:
            self.csrf_vencido -= 1
            return {"errcode": 1, "csrf": "Menu.csrf_err", **self._token(sessao)}
        assert corpo["csrf"] == sessao["csrf"]
        novo = self._token(sessao)
        if consulta == "system/user_logout":
            sessao["logado"] = False
            return {"errcode": 0, **novo}
        dados = corpo["data"]
        if consulta == "system/user_login_nonce":
            assert dados["username"] == "admin"
            if self.recusa:
                return {"err": 1, "errorCategory": self.recusa, "waitTime": 1, **novo}
            sessao["primeiro"] = dados["firstnonce"]
            sessao["final"] = dados["firstnonce"] + secrets.token_hex(32)
            return {
                "err": 0, "salt": SAL, "iterations": 100, "servernonce": sessao["final"], **novo,
            }  # fmt: skip
        assert consulta == "system/user_login_proof"
        return {**self._confere(sessao, dados), **novo}

    def _confere(self, sessao: dict, dados: dict) -> dict:
        self.logins += 1
        final = sessao["final"]
        assert dados["finalnonce"] == final
        mensagem = f"{sessao['primeiro']},{final},{final}".encode()
        salgada = hashlib.pbkdf2_hmac("sha256", self.senha.encode(), bytes.fromhex(SAL), 100)
        guardada = hashlib.sha256(_hmac(b"Client Key", salgada)).digest()
        assinatura = _hmac(mensagem, guardada)
        chave = bytes(
            a ^ b for a, b in zip(bytes.fromhex(dados["clientproof"]), assinatura, strict=True)
        )
        if hashlib.sha256(chave).digest() != guardada:
            self.erros += 1
            return {"err": 1, "errorCategory": "user_pass_err", "count": self.erros}
        sessao["logado"] = True
        prova = _hmac(mensagem, _hmac(b"Server Key", salgada)).hex()
        return {"err": 0, "level": 2, "serversignature": "00" if self.falsario else prova}
