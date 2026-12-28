# Como o AX2S é monitorado

A integração consulta o painel do Huawei WiFi AX2S, modelo WS7000-42, na rede local. As observações de campo registradas em dezembro de 2026 correspondem ao firmware 2.1.0.221 em modo repetidor. As respostas podem variar entre versões e modos de operação.

## Arquitetura

Cada entrada de configuração cria um cliente `Roteador` e um coordenador `Coletor`. O cliente combina os dados de sistema, ligação com o modem, rádios e aparelhos em uma única `Leitura`. O coordenador distribui essa leitura às entidades a cada 60 segundos. O número de sensores individuais não multiplica as consultas ao roteador.

A configuração e a reautenticação ocorrem na interface do Home Assistant. A integração usa o cadastro de dispositivos do Home Assistant para identificar aparelhos que o repetidor reconhece apenas pelo MAC.

O projeto [vmakeev/huawei_mesh_router](https://github.com/vmakeev/huawei_mesh_router) serviu de referência para o protocolo. A implementação do cliente é própria e se limita às operações de consulta e ao gerenciamento da sessão.

## Sessão e tratamento de erros

- A página solicita a senha de administração e usa o usuário fixo `admin`. O cliente segue a variante de SCRAM do painel e verifica a resposta do roteador. Os testes de compatibilidade usam entradas fictícias e valores de referência gerados pelo JavaScript do equipamento.
- Os pedidos POST incluem os dados de proteção CSRF da sessão. O painel pode renová-los a cada resposta.
- Uma consulta inexistente e uma sessão expirada podem produzir HTTP 404. A consulta `heartbeat` distingue as situações. Se uma sessão existente expirar, o cliente tenta entrar novamente uma vez na mesma coleta.
- No equipamento observado, a sessão permaneceu válida após 68 segundos de inatividade. Por isso não há sinal periódico de presença entre coletas.
- O navegador e a integração permaneceram conectados durante cinco coletas e uma renovação de sessão. Abrir o painel não inicia a pausa. O valor de `UserNumber` permaneceu em 1 mesmo com duas sessões abertas.
- Se o roteador atingir o limite de usuários, bloquear o login ou perder novamente a sessão, o coordenador espera 10 minutos e preserva a última leitura. Se ainda não houve leitura válida, solicita ao Home Assistant uma nova tentativa depois da pausa.
- Uma senha recusada aciona a reautenticação. Ao descarregar a integração ou encerrar o Home Assistant, o cliente tenta fechar a sessão.

## Aparelhos, sinal e tráfego

`HostInfo` também contém aparelhos antigos. Só entram na contagem os registros ativos segundo `Active46` e com MAC válido. Uma resposta vazia é tratada como erro de leitura porque o firmware observado costuma manter os registros antigos. Uma lista válida composta apenas por aparelhos inativos resulta em contagem zero.

O sinal em dBm vem de `staRssi`. O campo `rssi` usa outra escala. Leituras de sinal, canal e velocidade iguais a zero indicam falta de medição. Um contador de tráfego zerado é válido.

`RxKBytes` representa dados baixados pelo aparelho e `TxKBytes` os enviados. Em uma transferência de 204.800 KiB, o contador de recepção aumentou 220.075 KiB, incluindo o restante do tráfego no período. A atualização observada ocorreu aproximadamente uma vez por minuto. O Home Assistant recebe os valores em KiB como totais crescentes que podem reiniciar quando o AX2S é desligado.

Em modo repetidor, os campos `UpRate`, `DownRate` e a velocidade da ligação com o modem vieram zerados. A integração omite essas taxas. A velocidade de enlace de cada aparelho pode estar disponível separadamente.

## Privacidade

A integração não consulta `WlanGuideBasic`, que trata da senha do Wi-Fi. O nome da rede usada pelo repetidor pode aparecer como atributo de ligação. O diagnóstico retira os MACs das chaves do dicionário de aparelhos antes de ocultar os campos sensíveis. O campo de modelo também é ocultado porque vem de `FriendlyName`. Consulte [SECURITY.md](../SECURITY.md).
