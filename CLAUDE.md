# ht-llm-proxy

Portão do Ollama no Mac mini (ver README.md e docs/plano.md).

## Regras
- Nunca faça commit direto na main. Trabalhe em um branch e abra um pull request.
- Documentação, commits e PRs em português do Brasil. Código, nomes, comentários e logs em inglês.
- Nada é instalado, alterado ou reiniciado no Mac mini sem o ok do Michael: Ollama, Podman,
  cloudflared, Tailscale, Guacamole e os contêineres. Modelos novos também.
- Nunca escutar em 0.0.0.0, nunca passar o LLM pelo túnel do Cloudflare. Outras máquinas só pelo Tailscale.
- Toda mudança no Mac mini vem com um script de reversão. Os que usam sudo são rodados pelo Michael.
- Poucas dependências, com versão fixada.
