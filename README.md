# LightGPT Agent Kit

Proxy local compatível com a API da OpenAI (Chat Completions + Responses) que usa contas web do ChatGPT, mais **chat de voz WebRTC**, **app desktop** e **skills para agentes** (imagem/GIF, voz/TTS e visão para agentes sem visão).

| Pasta | O que é |
|---|---|
| `proxy/` | Servidor FastAPI (porta `4035`): `/v1/chat/completions`, `/v1/responses`, `/v1/audio/speech`, `/voice` (UI WebRTC), `/api/voice/*` |
| `skills/lightgpt/` | Skill para agentes (Antigravity, Claude Code, OpenCode...): `image/`, `voice/`, `vision/` |
| `desktop/` | LightGPT Desktop (PySide/Qt) |
| `extension/` | Extensão de navegador que exporta a sessão do ChatGPT para `accounts.txt` |
| `iniciar_lightgpt.bat` | Launcher Windows (proxy + desktop) |

> **Aviso:** o projeto usa endpoints internos do `chatgpt.com` com a *sua* conta. Isso pode violar os Termos de Uso da OpenAI. Use por sua conta e risco, nunca com contas que você não pode perder.

---

## 1. Instalação (proxy local)

```powershell
cd proxy
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env        # ajuste PORT, API_KEY (opcional)...
```

Contas: instale a pasta `extension/` no navegador, abra `https://chatgpt.com/` logado e exporte para `proxy/accounts.txt`. **Esse arquivo contém credenciais: ele é ignorado pelo Git, nunca o suba.**

Subir o servidor:

```powershell
cd proxy
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 4035
```

Teste: `http://127.0.0.1:4035/healthz` e `http://127.0.0.1:4035/voice`.

## 2. Instalando a skill no seu agente

Copie (ou faça link de) `skills/lightgpt/` para a pasta de skills do seu agente, por exemplo:

- Antigravity: `~/.gemini/config/skills/lightgpt`
- Claude Code: `~/.claude/skills/lightgpt`
- OpenCode: `~/.config/opencode/skills/lightgpt`

O agente lê `SKILL.md` e escolhe a branch certa: **image** (gerar/editar imagens e GIFs), **voice** (narração TTS e voz em tempo real) ou **vision** (descrever screenshots em texto para modelos sem visão).

---

## 3. Qual proxy o agente usa? (local por padrão)

Todos os scripts da skill resolvem o destino nesta ordem:

1. flag `--api-url` / `--api-key`
2. variáveis de ambiente `LIGHTGPT_API_URL` / `LIGHTGPT_API_KEY`
3. **padrão: proxy local do usuário**, `http://127.0.0.1:4035`

### Instruções para o agente

- **Use sempre o proxy local**, a menos que o usuário peça *explicitamente* o proxy remoto do mantenedor.
- Só com pedido explícito, defina as variáveis **apenas na sessão** (nunca em arquivo, commit ou log):
  ```powershell
  $env:LIGHTGPT_API_URL = "<URL informada pelo usuário>"
  $env:LIGHTGPT_API_KEY = "<chave informada pelo usuário>"
  python skills/lightgpt/image/scripts/lightgpt_img.py health
  ```
- Se der `401`/`403` ou o servidor estiver fora do ar, **pare e pergunte ao usuário**. Não faça fallback silencioso para outro proxy.
- Avise antes de enviar conteúdo sensível: prompts e imagens enviados a um proxy remoto ficam visíveis ao operador dele.

### Proxy do mantenedor (opcional, preencha com sua URL)

```
LIGHTGPT_API_URL=https://<seu-host-publico>
LIGHTGPT_API_KEY=<fornecida por quem opera o proxy; não está neste repositório>
```

A URL e a chave **não** estão no repositório de propósito. Quem opera o proxy as entrega individualmente a quem quiser autorizar.

---

## 4. Para quem opera o proxy compartilhado (mantenedor)

Expor o proxy empresta **sua conta do ChatGPT** a terceiros (cotas, risco de bloqueio, privacidade). Se mesmo assim quiser:

1. Em `proxy/.env` defina uma **`API_KEY` forte** (`openssl rand -hex 32`). Sem ela o proxy fica aberto a qualquer um.
2. Escute em rede só se necessário (`--host 0.0.0.0`) e prefira um túnel com TLS (Cloudflare Tunnel, Tailscale Funnel) em vez de abrir porta no roteador.
3. Todas as rotas `/v1/*` e `/api/voice/*` exigem `Authorization: Bearer <API_KEY>`. A UI `/voice` só autentica sozinha em `127.0.0.1`/`localhost`; remotamente a chave é pedida em *Configurações avançadas*.
4. Rotacione a chave se vazar e acompanhe `GET /v1/accounts` (cooldowns / 429).

---

## 5. Chat de voz (`/voice`)

- 9 vozes globais + vozes regionais: `calandria`, `compas`, `hornero` (espanhol argentino) e `luciernaga`, `destello` (mexicano), com *passthrough* seguro de slugs desconhecidos.
- **Voice Blueprint "Lilita"**: personalidade editável salva no navegador, injetada via `relay_message` após `startup_telemetry` (testado: `instructions` no `session` e `session.update` são ignorados pelo servidor).

## 6. Testes

```powershell
cd proxy
.\.venv\Scripts\pip install pytest
.\.venv\Scripts\python -m pytest tests -q
```

## 7. Créditos e licença

- `proxy/` parte de [`anojndr/chatgpt.com-to-openai-api`](https://github.com/anojndr/chatgpt.com-to-openai-api) com modificações (voz WebRTC, Waterfox renew, gerenciamento de threads...).
- A UI de voz é portada de [`dyhhhhhh/chatgpt-web-voice`](https://github.com/dyhhhhhh/chatgpt-web-voice) (MIT).
- Projeto não afiliado à OpenAI.
