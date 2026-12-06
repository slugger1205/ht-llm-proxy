# ht-llm-proxy

Portão único do Ollama no Mac mini da Harada Technologies. Todo projeto que usa o LLM local passa
por aqui, com um token próprio, e ninguém fala com o Ollama direto.

**Estado:** só plano. Ainda não há código nem nada instalado no Mac mini.

## Por quê
Em 06/12/2026, um teste de dentro de um contêiner do Podman mostrou que o endereço
`192.168.127.254` (gateway do gvproxy) leva ao `127.0.0.1` do Mac. Assim, qualquer contêiner alcança:
- o Ollama em `11434`, sem autenticação, inclusive as rotas que baixam e apagam modelos;
- a API do vfkit em `61204`, que controla a VM do Podman;
- outros serviços locais (Guacamole, métricas do cloudflared, Tailscale, SSH da VM).

## O que este repositório vai ter
| Parte | O que faz |
| --- | --- |
| `llm-gateway` | Proxy em `127.0.0.1:11435`: token por projeto, rotas e modelos permitidos, fila com prioridade, streaming, log sem conteúdo |
| Regra da VM do Podman | nftables que bloqueia os contêineres no `192.168.127.254`, exceto a porta `11435`. Começa só registrando |
| Regra pf do macOS | Só o proxy (`_llmgate`) e o `root` chegam à porta `11434` |
| Scripts | Instalação e reversão de cada parte. Os que usam `sudo` são rodados pelo Michael |

## Projetos atendidos
| Projeto | Prioridade | Como chega |
| --- | --- | --- |
| wecook (chat) | 1 | Contêiner, `http://192.168.127.254:11435` |
| Ledger Axioma (inclui o leitor de recibos) | 2 | Contêiner, `http://192.168.127.254:11435` |
| Administração | sem fila | `sudo` no próprio Mac |

## Documentos
- [Plano de implantação](docs/plano.md)
- Plano detalhado (Claude Doc): https://claude.ai/artifact/EtRZrk7LU5XqA7uc9JxYKe
