# Edge Levels v1 — checklist de lançamento

Siga na ordem. Cada etapa depende da anterior.

---

## ☐ 0. O repositório

O site vai para **`hel1v/edgelevels-coming-soon`**, que já está ligado ao Railway e ao domínio. Nada muda no Railway.

- Antes do upload, **apague da raiz** os arquivos antigos: `index.html`, `robots.txt`, `og-image.png` e os 9 `favicon*`. (`Dockerfile`, `server.py`, `.dockerignore` e `.gitignore` são substituídos pelo upload.)
- Renomear o repositório é opcional (o GitHub redireciona o nome antigo). Se renomear, troque também o `repo:` em `src/admin/config.yml` e confira se o Railway continua publicando.
- O `hel1v/edge-levels-site` (plataforma V9) fica para a fase 2. Sugestão: deixá-lo **privado**.

---

## ☐ 1. Contas (comece pelo DNS, que demora a propagar)

**Kit (e-mail)** — kit.com, plano grátis
1. Crie a conta.
2. Autentique o domínio edgelevels.com nas configurações de e-mail (o Kit mostra os registros DNS). **Faça primeiro**: pode levar horas.
3. Crie um formulário **inline** (o visual não importa).
4. No formulário: ligue a confirmação por e-mail (double opt-in), cole o texto de `email-templates/1-confirmacao-kit.md` e defina o redirecionamento após confirmar para `https://edgelevels.com/welcome`.
5. **Mude para o plano grátis (Newsletter)** em Settings → Account & Billing, para a conta não travar no fim do teste de 14 dias. A sequência de boas-vindas (`email-templates/2-...`) só existe no plano pago; por enquanto o checklist é entregue pela página `/welcome`.
6. Em "publicar formulário → HTML", copie só o endereço do `action="..."` (formato `https://app.kit.com/forms/1234567/subscriptions`).

**Umami (métricas)** — cloud.umami.is, plano grátis
1. Crie a conta → Add website → edgelevels.com.
2. Copie o **Website ID**.

**E-mail de contato** — o site mostra `hello@edgelevels.com` no rodapé, na página de privacidade e na página de boas-vindas. Crie esse endereço (um redirecionamento grátis para o seu e-mail serve) ou troque em `config.json`.

---

## ☐ 2. Configurar (uma vez, antes do upload)

Em `config.json`:
- `kit_form_action` → o endereço copiado do Kit
- `umami_website_id` → o ID do Umami
- `contact_email` → se mudou
- `markets` / `timeframes` → já estão "Forex · Indices · Gold" / "H1 to Daily"

O `src/admin/config.yml` já aponta para `hel1v/edgelevels-coming-soon`, branch `main`.

---

## ☐ 3. Subir no GitHub

GitHub → repositório → **Add file → Upload files** → arraste **todo o conteúdo** desta pasta (`src`, `content`, `email-templates` e os arquivos da raiz). Commit.

> Os arquivos `.gitignore` e `.dockerignore` começam com ponto. Se o Windows não mostrar, ative "Itens ocultos".

---

## ☐ 4. Conferir o Railway

1. **Deployments → Build logs**: o build deve terminar com `Built N level(s) -> public/`.
2. Se aparecer `BUILD STOPPED`, a mensagem diz o arquivo e o problema. O site no ar não muda até corrigir.
3. O site novo **não precisa** de volume nem de variáveis de ambiente.

---

## ☐ 5. Ligar o admin (`edgelevels.com/admin`)

1. GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate.
   - Repository access: **Only select repositories** → o repositório do site.
   - Permissions → Repository permissions → **Contents: Read and write**. Validade: 1 ano.
2. Abra `edgelevels.com/admin` → **Sign In with Token** → cole. Repita no celular, se quiser postar de lá.
3. Perdeu o aparelho? Apague o token no GitHub e o acesso morre na hora.

---

## ☐ 6. Publicar as primeiras análises (2 ou 3)

Pelo admin: **Levels → New Level** → preencha, arraste o print (ou cole o link do snapshot do TradingView), marque os 5 critérios → **Publish**. Em 1 a 2 minutos ela está no ar.

Depois, **apague as 3 pastas de exemplo** em `content/levels/` (as que começam com `2026-` e têm `draft: true`).

---

## ☐ 7. Testar (15 minutos)

- [ ] Cadastro com o seu e-mail → chegou a confirmação → clicou → caiu em `/welcome` → baixou o PDF.
- [ ] Umami mostra os eventos `signup`, `level_open`, `cta_click`.
- [ ] Link de uma análise colado no WhatsApp mostra o gráfico na prévia.
- [ ] No celular: abrir uma análise, deslizar para a próxima, dar zoom no gráfico.
- [ ] `edgelevels.com/email/` mostra o rascunho do e-mail da semana.

---

## ☐ 8. Divulgar

- **Link no perfil do canal** (YouTube Studio → Personalização → Links): `https://edgelevels.com`. É o único link que funciona para quem vem dos Shorts.
- Links em descrições de **Shorts não são clicáveis**. Nos Shorts: fale e mostre "edgelevels.com" na tela e use "vídeo relacionado" apontando para um vídeo longo.
- Vídeos longos: link na descrição com UTM, ex. `https://edgelevels.com/?utm_source=youtube&utm_content=nome-do-video` (precisa dos recursos avançados do canal ativados).
- Um post na aba **Community** anunciando o site e o checklist grátis.

---

## Rotina semanal

1. Até sábado: publique as análises da semana e atualize os status das anteriores (no admin: campo **Status** + um item em **Log**).
2. Domingo de manhã: siga `email-templates/3-email-de-domingo.md` (uns 5 minutos).

---

## Lições (como publicar)

1. Admin → **Lessons → New Lesson**.
2. Preencha **Title**, **Summary** (até 220 caracteres), **Topic** e, se fizer parte do curso, o **Lesson number** (1, 2, 3...). Lições numeradas aparecem primeiro, em ordem; as sem número vêm depois, das mais novas para as mais antigas.
3. **YouTube**: cole o link do vídeo da lição; ele aparece no topo da página. Sem vídeo, use uma **Cover** (ou deixe vazio para a capa da marca).
4. Escreva o texto em **The lesson**. Use `##` para dividir em partes. Pode arrastar imagens para dentro do texto; prints do TradingView são cortados automaticamente.
5. **Publish**. Em 1 a 2 minutos a lição está em `edgelevels.com/lessons`.

O link "Lessons" no menu, no rodapé e no card da home só aparece depois da primeira lição publicada. Lições publicadas nos últimos 7 dias entram sozinhas no e-mail de domingo (`/email/`).

---

## Melhorias futuras (anotadas, não feitas)

- [ ] **Proteger `/email/`** com senha ou endereço difícil de adivinhar. Hoje qualquer um com o link vê o rascunho (só tem conteúdo já publicado).
- [ ] **Coração / like nas análises**: precisa de contador no servidor (Railway + volume). Vale quando houver tráfego.
- [ ] **Login "Entrar com GitHub" no admin** (serviço de login no Cloudflare Workers); hoje é por token.
- [ ] **E-mail automático ao publicar**: Kit pago (automação por RSS usando `/levels/feed.xml`) ou GitHub Action chamando a API do Kit.
- [ ] **PDF da checklist**: versão clara para imprimir e botão clicável "See this week's levels".
- [ ] **Credibilidade / Sobre**: a definir.
- [ ] **Gráfico no e-mail mais legível**: na versão do e-mail, cortar a imagem perto da zona (metade direita) para os textos Supply/Entry/Target ficarem legíveis.
- [ ] **E-mail compacto em semanas cheias**: com 6 ou mais levels, usar cards sem gráfico ou gráfico menor, para o e-mail não ficar longo demais.
- [ ] **Texto de prévia do e-mail** (aparece abaixo do assunto): trocar o "Marked before the move.", que ficou genérico. Não precisa reforçar isso toda semana. Pensar em algo novo antes do próximo domingo.

---

## Próximas fases (ordem combinada)

1. **Lições** — seção pronta (13/12/2026). Publicar 1 por semana, junto com o vídeo do YouTube.
2. **Nota da zona S/A/B**: começa manual, como um campo no admin.
3. **Alertas automáticos**: TradingView (plano Essential ou acima + 2FA) → webhook no Railway → atualiza o status no GitHub. Triggered automático; Worked/Failed com confirmação.
4. **Painel de tendência**: dados diários de preço; perto da fase paga.
5. **E-mail por análise** (Kit Creator, RSS ou API): opt-in "cada análise" por etiqueta; domingo continua sendo o principal.

Princípio para a fase paga: o que é grátis hoje continua grátis. O pago traz coisas novas, e os primeiros inscritos ganham preço de fundador.

## Busca (feito em 13/12/2026)

- Google Search Console: domínio verificado (registro TXT no Cloudflare; **não apague**) e sitemap enviado.
- Bing Webmaster Tools: site verificado por CNAME no Cloudflare (**não apague** o registro `2bf98b...` → verify.bing.com) e sitemap enviado.

---

## Referência

**Status de uma análise**

| Status | Quando usar |
|---|---|
| `active` | publicada, preço ainda não chegou na zona |
| `triggered` | preço tocou a zona |
| `worked` | bateu o alvo antes da invalidação |
| `failed` | tocou a zona e depois bateu a invalidação |
| `cancelled` | perdeu o motivo antes de tocar |
| `expired` | não voltou à zona no prazo |

Nunca edite o raciocínio original: mudanças entram no **Log**, com data.

**Regras que o build verifica sozinho** (se falhar, o site não atualiza): RR mínimo de 1:2, os 5 critérios marcados, zona/stop/alvo do lado certo, print presente.

**Placar**: fica escondido até haver 5 análises encerradas (`worked` + `failed`). O número está em `config.json` → `scoreboard_min_closed`.

**Vídeos do canal**: a home puxa sozinha os 3 vídeos mais recentes (sem Shorts) a cada deploy. Para fixar vídeos: `config.json` → `"youtube_pinned": ["ID1","ID2"]`.

**Sem o admin**: copie `content/_level-template`, renomeie (ex. `2026-12-14-eurusd-h4`), coloque o `chart.png` e preencha o `index.md`. Suba a pasta em `content/levels/` pelo GitHub.

**Prévia no PC**: abra `Site Em Breve/edgelevels-v1-preview/index.html` (não suba essa pasta). Os arquivos de `src/` são modelos e aparecem brancos se abertos direto.

**Páginas que existem**: `/` · `/levels` · `/levels/<análise>` · `/privacy` · `/welcome` (pós-confirmação, não indexada) · `/email/` (rascunho semanal, não indexada) · `/admin` · `/levels/feed.xml` (RSS).
