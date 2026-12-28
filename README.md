# Huawei AX2S para Home Assistant

Acompanhe a ligação do **Huawei WiFi AX2S** com o modem e veja quais aparelhos estão conectados ao repetidor. Para cada aparelho, a integração mostra os dados baixados e enviados. No Wi-Fi, mostra também o sinal recebido pelo AX2S.

A coleta é local, somente leitura, a cada 60 segundos. O projeto é independente e não tem vínculo com a Huawei.

[Instalação](#instalação) · [Configuração](#configuração) · [Sensores](#sensores) · [Solução de problemas](#solução-de-problemas) · [Como contribuir](CONTRIBUTING.md)

## Compatibilidade

| Item | Referência do projeto |
| --- | --- |
| Equipamento | Huawei WiFi AX2S, modelo WS7000-42 |
| Firmware observado | 2.1.0.221 |
| Uso em campo | Repetidor conectado ao modem principal |
| Ambiente de testes | Home Assistant 2026.12.3 com Python 3.14 |
| Idiomas | Português do Brasil e inglês |

A compatibilidade com outras versões de firmware, outros modelos e o uso como roteador principal ainda precisa de confirmação. A versão mínima do Home Assistant também está em aberto.

## Instalação

Escolha um método. Depois de instalar ou atualizar, **reinicie o Home Assistant**.

### HACS

1. Abra o HACS e escolha **Repositórios personalizados** no menu de três pontos.
2. Adicione `https://github.com/asleugim/ha-huawei-ax2s` com o tipo **Integração**.
3. Procure **Huawei AX2S** e clique em **Baixar**.

### Cópia manual

1. Baixe o código pelo menu **Code → Download ZIP** do GitHub e extraia o arquivo.
2. Encontre a pasta de configuração do Home Assistant, onde fica `configuration.yaml`. Se usa Docker, procure a pasta do host montada em `/config`.
3. Copie a pasta [huawei_ax2s](custom_components/huawei_ax2s) inteira para `custom_components` na pasta de configuração. Crie `custom_components` se necessário.

O arquivo deve ficar em `custom_components/huawei_ax2s/manifest.json`, ao lado dos arquivos Python da integração.

Se tiver Bash, pode fazer a mesma cópia na raiz deste projeto com o comando abaixo. Substitua o caminho pela pasta que contém `configuration.yaml`.

```bash
bash instalar.sh /caminho/para/config
```

Para atualizar, repita o método de instalação. O script substitui os arquivos distribuídos e preserva os demais arquivos locais.

## Configuração

1. Localize o IP do **AX2S**. Em modo repetidor, procure o aparelho na lista de dispositivos conectados ao modem principal e confirme que o endereço abre o painel da Huawei.
2. No Home Assistant, abra **Configurações → Dispositivos e serviços → Adicionar integração → Huawei AX2S**.
3. Informe o IP do AX2S sem `http://` ou barra final e a senha **de administração do roteador**. A senha usada para conectar aparelhos ao Wi-Fi pode ser diferente.
4. Abra o dispositivo **Roteador Huawei**. Confira se **Coleta** mostra **Ativa** e verifique a **Ligação com o modem**.

O Home Assistant precisa alcançar diretamente o roteador. Se o endereço mudar, use **Reconfigurar** no menu da integração. As instalações existentes mantêm o endereço já cadastrado.

> [!IMPORTANT]
> A página do AX2S usa HTTP. Use a integração em uma rede local confiável, confirme o endereço de destino e proteja a configuração e os backups do Home Assistant.

## Sensores

| Grupo | O que você pode acompanhar |
| --- | --- |
| Ligação com o modem | Conexão, meio da ligação, sinal em dBm e canal quando disponíveis. O atributo `rede_wifi` identifica a rede usada pelo repetidor. |
| Roteador | Rádios de 2,4 e 5 GHz, horário do último início e indicação de atualização de firmware disponível. |
| Aparelhos conectados | Total e contagens por cabo, 2,4 GHz e 5 GHz. O atributo `aparelhos` contém a lista detalhada. |
| Por aparelho | Dados baixados e enviados, sinal no Wi-Fi e atributos como porta, padrão e velocidade de enlace, quando informados. |
| Coleta | Estado da coleta e horário da última leitura válida no atributo `ultima_leitura`. |

**Como interpretar os dados**

- A ligação com o modem é o trecho entre o AX2S e o equipamento principal. Um enlace ativo pode coexistir com uma falha de internet na operadora.
- Os contadores medem volume acumulado do ponto de vista do aparelho. O roteador informa KiB e a exibição sugerida é GiB. Os contadores podem voltar a zero quando o AX2S reinicia. A velocidade de enlace em Mbps não mede o consumo em tempo real.
- Em modo repetidor, o AX2S muitas vezes omite os nomes. A integração procura o aparelho pelo MAC no Home Assistant, prioriza o nome dado pelo usuário e depois consulta o nome informado pelo AX2S. Sem nome, exibe o MAC.
- Quando um aparelho sai da rede do AX2S, seus sensores individuais ficam indisponíveis. Se voltar com o mesmo MAC, voltam a receber dados.

## Solução de problemas

| Sintoma | O que verificar |
| --- | --- |
| A integração não aparece | Confira o caminho do manifesto, reinicie o Home Assistant e recarregue a interface. |
| Roteador sem resposta | Confirme se o IP atual pertence ao AX2S e se a rede do Home Assistant alcança o painel. |
| Senha recusada | Verifique a senha administrativa antes de tentar novamente. Três erros podem provocar bloqueio temporário. Se a senha mudou, use o pedido de reautenticação. |
| Coleta pausada | Um bloqueio, o limite de sessões ou a perda repetida de sessão pode pausar a coleta por 10 minutos. Os últimos valores válidos continuam visíveis. Confira `ultima_leitura`. |
| Sinal ou canal ausente | Na ligação por cabo, esses dados não se aplicam. O firmware também pode devolver zero quando não há medição. |
| Resposta inesperada | Informe modelo, modo de operação, firmware e versões ao [abrir uma issue](https://github.com/asleugim/ha-huawei-ax2s/issues/new/choose). Remova os dados da rede antes de compartilhar mensagens. |

## Privacidade e contribuições

Os atributos podem mostrar o nome da rede, nomes de aparelhos, IPs, MACs e volumes de tráfego. Revise os painéis compartilhados e as capturas de tela. A integração não altera o roteador, não instala atualizações e não consulta a página de senha do Wi-Fi.

[Segurança e privacidade](SECURITY.md) · [Guia de contribuição](CONTRIBUTING.md) · [Decisões técnicas](docs/desenho.md) · [Licença MIT](LICENSE)
