# Como contribuir

Relatos de funcionamento em outros firmwares e modos de operação ajudam a definir a compatibilidade do projeto. Informe o modelo, o firmware, o modo de conexão com o modem, as versões do Home Assistant e da integração, os passos e o resultado observado.

Retire nomes de rede e de aparelhos, IPs, MACs, números de série e dados de sessão. Para falhas de segurança, siga [SECURITY.md](SECURITY.md).

## Preparar e testar uma mudança

Crie uma branch em seu fork e faça a alteração. Na raiz do projeto, com Bash e Docker para contêineres Linux, rode o script de validação.

```bash
bash testar.sh
```

O script constrói uma imagem com o Home Assistant 2026.12.3, monta o repositório em modo de leitura e executa Ruff e pytest. As consultas do cliente usam um AX2S simulado na interface de loopback. A suíte dispensa roteador físico e credenciais reais.

Para conferir apenas o estilo e a formatação, use Python 3.14 e Ruff 0.17.8.

```bash
ruff check .
ruff format --check .
```

O pacote `pytest-homeassistant-custom-component` 0.13.375 usa uma versão anterior do Home Assistant. O [Dockerfile de testes](Dockerfile.testes) ajusta uma importação na imagem para a versão de referência. Ao atualizar essas dependências, revise se o ajuste ainda é necessário.

## Organização do código

| Arquivo em `custom_components/huawei_ax2s/` | Responsabilidade |
| --- | --- |
| `roteador.py` | Cliente HTTP, sessão e interpretação das respostas |
| `coordinator.py` | Atualizações periódicas, pausa e recuperação de falhas |
| `__init__.py` e `config_flow.py` | Carregamento, configuração, reconfiguração e reautenticação |
| `entity.py`, `sensor.py` e `binary_sensor.py` | Identificação do roteador, nomes, estados e atributos |
| `diagnostics.py` | Ocultação de informações da rede |
| `translations/` e `icons.json` | Textos em português e inglês e ícones das entidades |

As [decisões técnicas](docs/desenho.md) explicam quais consultas são usadas e como interpretar os contadores.

## Antes de enviar um pull request

- Mantenha a integração somente leitura. Use valores fictícios em `tests/roteador_falso.py` e evite anexar respostas reais do painel.
- Cubra o cliente em `tests/test_roteador.py` e o comportamento das entidades e dos fluxos em `tests/test_integracao.py`.
- Para novos campos, verifique diagnóstico, histórico e atributos. Atualize as traduções em ambos os idiomas.
- Revise `git diff` e relate o que foi validado, incluindo eventuais limitações.

## Publicar uma versão

1. Confira a versão em `manifest.json` e atualize as instruções para quem usa versões anteriores.
2. Mantenha uma descrição no repositório, Issues habilitadas e tópicos como `home-assistant`, `hacs`, `huawei` e `ax2s`. Habilite o [relato privado de vulnerabilidades](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository).
3. Confira as validações de testes, Hassfest e HACS no GitHub Actions e verifique a instalação como [repositório personalizado](https://www.hacs.xyz/docs/faq/custom_repositories/).
4. Crie uma release com uma tag correspondente à versão, por exemplo `v1.0.1`. A [estrutura padrão para integrações do HACS](https://www.hacs.xyz/docs/publish/integration/) permite distribuir os arquivos diretamente da pasta da integração.
