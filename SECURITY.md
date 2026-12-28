# Segurança e privacidade

## Relatar uma vulnerabilidade

Use o [relato privado do GitHub](https://github.com/asleugim/ha-huawei-ax2s/security/advisories/new). Caso a opção esteja indisponível, abra uma issue solicitando um canal reservado. Guarde os detalhes da falha para a conversa privada.

Descreva o impacto, a versão do Home Assistant, a versão da integração, o firmware e a forma de reproduzir o problema com dados fictícios. Omita credenciais, cookies, tokens, identificadores de sessão, backups e capturas de rede.

## Dados da instalação

- A comunicação usa HTTP na rede local. Confirme o endereço do AX2S e restrinja o acesso ao painel administrativo a uma rede confiável.
- O Home Assistant guarda a senha administrativa na entrada da integração. Proteja a pasta de configuração e os backups.
- Os estados, atributos e nomes das entidades podem identificar a rede e os aparelhos. O histórico de tráfego e horários de conexão também pode revelar hábitos de uso.
- O diagnóstico disponibilizado pela integração oculta endereço, senha, nome do roteador, nome da rede, IPs, MACs e nomes dos aparelhos. Ainda pode conter versões, horários, sinal, portas e volumes de dados. Revise o arquivo antes de compartilhá-lo.
- A ocultação do diagnóstico não se estende a painéis, históricos, capturas de tela nem a registros de outros componentes.

Se uma credencial for publicada por engano, troque-a, encerre as sessões afetadas e remova o material exposto.
