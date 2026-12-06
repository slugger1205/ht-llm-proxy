# Plano de implantação

Versão de 06/12/2026. O plano detalhado e as discussões estão no Claude Doc
https://claude.ai/artifact/EtRZrk7LU5XqA7uc9JxYKe.

## Decisões (Michael, 06/12/2026)
- O Ollama é infraestrutura do Mac mini e atende vários projetos (hoje: wecook e Ledger Axioma).
- Todos os clientes passam pelo proxy, inclusive processos que rodam direto no macOS.
- O chat do wecook tem prioridade sobre os outros projetos até haver mais recursos.
- A regra da VM do Podman entra antes do proxy, porque fecha o vfkit e o Ollama de imediato.
- O código fica neste repositório, separado do wecook-plataforma.

## Restrições
- O Ollama não muda: LaunchDaemon `com.ollama.server`, `127.0.0.1:11434`, `NUM_PARALLEL=1`,
  `MAX_LOADED_MODELS=1`. Nunca abrir o app do Ollama.
- Nunca escutar em `0.0.0.0` e nunca passar o LLM pelo túnel do Cloudflare.
- Outras máquinas, quando houver, só pelo Tailscale.
- Nada é instalado, alterado ou reiniciado no Mac mini sem o ok do Michael. Modelos novos também.

## Serviços em 127.0.0.1 no Mac (lsof, 06/12/2026)
| Porta | Processo | Risco com acesso dos contêineres |
| --- | --- | --- |
| 61204 | vfkit (API da VM do Podman) | Alto |
| 11434 | ollama | Alto |
| 8080 | gvproxy (Guacamole) | Médio |
| 20241 | cloudflared (root) | Médio |
| 59817 | IPNExtension (Tailscale) | Baixo |
| 61196 | gvproxy (SSH da VM) | Baixo |
| 7768 | Spotify | Baixo |

Nenhum contêiner tem esses endereços na configuração (`podman inspect`, 06/12/2026).

## Regras do proxy
1. `Authorization: Bearer <token>`, um token por projeto, guardado só como hash.
2. Só as rotas e os modelos do perfil do projeto. Nenhum projeto baixa, cria ou apaga modelos.
3. O proxy limita `num_predict` e pode fixar `num_ctx` e `keep_alive` por perfil.
4. Uma requisição por vez ao Ollama. A fila sai por prioridade e, dentro dela, por ordem de chegada.
   Uma resposta em andamento nunca é interrompida.
5. Fila cheia: 429 com `Retry-After`.
6. Corpo até 1 MB (10 MB para o perfil com imagem).
7. Streaming repassado sem juntar.
8. Log de uma linha por pedido, sem o conteúdo, guardado por 30 dias.
9. `GET /health` sem token.

## Ordem
| Passo | O que muda | Como desfazer |
| --- | --- | --- |
| 1. Regra da VM, só registrando (3 dias, com uma execução do Ledger Axioma) | Nada é bloqueado | Apagar a tabela nftables |
| 2. Regra da VM bloqueando | Contêineres só chegam à `11435` no gateway | `podman machine ssh sudo nft delete table inet llmgate` |
| 3. Proxy | LaunchDaemon na `11435`; a `11434` continua como está | Script de remoção |
| 4. Tokens e perfis | Um token por projeto | Apagar o perfil |
| 5. Migrar clientes | Scripts no macOS usam `127.0.0.1:11435` | Voltar o endereço |
| 6. Teste do pf | Anchor por alguns minutos | `sudo pfctl -a com.harada.llmgate -F all` |
| 7. pf no boot | Só `_llmgate` e `root` na `11434` | Mesmo comando e remover o LaunchDaemon |
| 8. Conferir | `11434` falha e `11435` responde com token, de dentro de um contêiner | Não se aplica |

## Em aberto
- Modelos do Ledger Axioma.
- Implementação do proxy: recomendação de um serviço próprio em Python com uma dependência fixada.
