# Edge Levels • passagem de trabalho para Claude • 18/12/2026

Base Git 8664b13 (main). Trabalho local na branch codex/mobile-home.
Antes de continuar, confira git status e preserve ajustes locais ainda sem commit.
Se este documento já estiver na árvore, confira o histórico antes de reaplicar o patch.

## Mudanças

- src/index.html e src/assets/site.css — removidos o fade e o deslocamento da abertura durante a rolagem. Até 700 px o canvas ocupa uma faixa própria após os botões. Acima disso continua como fundo. Mantida a preferência por movimento reduzido. Até 900 px a prévia e o ticker duplicados ficam ocultos.
- Texto inicial mais curto, inscrição gratuita em destaque, Explore levels como link. Latest levels vem antes de Trend strength. Cadastro sem animação de entrada para funcionar diretamente em /#signup.
- src/partials/topbar.html e src/assets/site.js — marca e inscrição visíveis, menu recolhível até 900 px com Pro, Trend e navegação anterior. Fecha com Escape, perda de foco ou clique externo.
- Sem dados, a grade de tendência fica oculta e a nota permanece. A prévia desktop mantém a zona mais recente. Com dados parciais aparecem os mercados disponíveis. Score zero é válido.
- build.py, src/index.html e src/levels.html — filtro Touched usa o status interno triggered. O resumo mantém a contagem original de zonas em aberto. Nenhuma alteração em cálculos de R, níveis, preços, API ou pagamentos.

## Verificação e continuidade

Build local com quatro aulas e quatro análises, feed externo do YouTube desativado no teste. Chromium em 320, 360, 390, 430, 700, 768, 901 e 1366 px. Menu, Escape, largura, CTA, rolagem e abertura direta de /#signup. API simulada com 0, 1 e 10 mercados. Touched testado no estado vazio e retorno a All. Validar com zona tocada real, celular físico, API e feed reais. Nenhuma inscrição enviada.

Após integrar, executar python build.py e revisar a home e /levels. Verificar publicação no Railway separadamente. Evitar sobrescrever o trabalho que tenha ficado apenas no computador do proprietário.

## Refinamento visual • 18/12/2026

O primeiro envio ao GitHub foi concluído na branch codex/mobile-home, commit d2b59b5 (mesma árvore do 7ddb967 local). Não reaplique o patch do ZIP. Use o histórico remoto como referência.

- Home — o destaque de desktop usa a miniatura e a data da análise pública mais recente enquanto o painel aguarda dados. Clique abre a mesma análise dos cartões. O gráfico de fundo é ilustrativo e não exibe cotações simuladas. A animação aceita pausa e respeita movimento reduzido. Retiramos os chips de publicação repetidos.
- Celular — agrupamos os filtros, ajustamos a largura dos cartões e separamos os valores dos rótulos. A explicação do método usa uma lista compacta. A comparação do Pro agrupa os planos por recurso. A seção Pro vem após a metodologia e antes das aulas.
- Conteúdo — textos mais curtos em inglês. A lista de espera comunica aviso de abertura, sem garantir a vaga de fundador. Preços e número de vagas preservados. Alterado apenas o resumo da aula sobre contraparte. Miniaturas de aulas passam a preservar a imagem inteira.
- Testes locais no Chromium — 4 análises e 4 aulas, 8 larguras na home, 5 larguras em Pro, aulas, arquivo e detalhe de CHFJPY. Pausa e retomada, acesso ao Pro pelo menu, modal da análise, filtros, âncora de cadastro e rolagem. Feed do YouTube desativado e respostas de tendência simuladas nos testes. Nenhuma alteração na API, pagamentos, Kit ou regras de avaliação.
- Para revisar, conferir primeiro o estado remoto de main. Validar os dados reais e o comportamento do Chrome em aparelho físico após a publicação.

## Prévia do painel e revisão de texto • 18/12/2026

A pedido do proprietário, a abertura ficou sem a legenda do gráfico e o controle de pausa. A animação continua respeitando prefers-reduced-motion. O gráfico segue decorativo, sem preços simulados.

- build.py separa linhas de exemplo das leituras de /api/trend. Na ausência de pontuação gratuita válida, o bloco Sample scores mostra EURUSD e XAUUSD fictícios. O primeiro score gratuito válido, inclusive zero, oculta o bloco. As linhas com direção Pro continuam com a nota fechada.
- src/index.html, src/assets/site.js e src/assets/site.css usam um dialog nativo. O link de ajuda ou o toque numa linha explica a diferença entre força, direção e probabilidade. Os exemplos não alimentam a API ou o histórico.
- Textos da home, aulas e Pro mais curtos. Nenhum artigo, preço ou regra de acesso alterado.
- Para testar, verificar feed vazio, somente direção Pro, score gratuito zero e feed completo. Conferir teclado, Escape, botão de fechar e ausência de rolagem lateral. Testes locais com respostas simuladas. Confirmar leituras reais e persistência do volume no Railway separadamente.

## 18 dez 2026 · Revisão comercial e navegação

- A home mantém o título branco. A ação principal abre as zonas da página. A newsletter fica no link secundário e no cabeçalho. Textos mais diretos na home, aulas, metodologia, cadastro e Pro. Os artigos permanecem intactos.
- Trend está na navegação desktop. A página /about entra no menu, rodapé e sitemap e usa o caso de EURJPY da aula sobre tendência. Não há biografias ou credenciais novas.
- /levels#one-r explica a referência e o fechamento H4. Nas análises públicas, abrir o detalhe de 1R no modal e na página individual. Verificar a distância absoluta entre entrada e invalidação. A entrada explícita prevalece sobre o padrão (borda superior para compra, inferior para venda). Nenhuma mudança nas regras de cálculo ou acesso.
- QA local com feed vazio e sem buscar vídeos externos. Conferir menu, links, foco, modal e largura entre 320 e 1366 px. Conferidas as quatro distâncias de 1R.
- Pendências do proprietário para outra etapa incluem separar e testar os destinos no Kit, validar dados reais de tendência e trabalhar histórico e estatísticas. Os textos novos dos botões não alteram o envio.

## 18 dez 2026 · Critérios e alertas

- A home usa os cinco itens de CRITERIA e CHECK_TIPS em um carrossel circular, com texto sempre visível no cartão central. Sem JS, os cinco ficam em lista. O gesto horizontal usa Pointer Events e preserva rolagem vertical e zoom. Há setas, teclado, toque nas laterais e suporte a movimento reduzido.
- Em src/index.html os dois alertas SVG de Live alerts têm mais espaço interno. Conferir a margem do texto após mudanças de fonte.
- Teste local no Chromium em 320, 360, 390, 768 e 1366 px. Conferir a volta 1 ↔ 5, ambas as prévias e a largura dos textos SVG após carregar fontes.

## 18 dez 2026 · Gráfico de abertura

- Em src/index.html a ilustração começa perto do primeiro retorno à demanda. Alterna exemplos de reação e rompimento, com variações de direção, aproximação, impulso e pavios. A sequência é sintética e independente do feed, estatísticas e critérios de produção.
- A escala móvel usa a faixa existente, com margem reservada à etiqueta, espaçamento maior entre candles e contraste mais forte. Removidas as linhas aleatórias. A zona já aparece na primeira renderização, inclusive com movimento reduzido.
- QA em Chromium de 320 a 1366 px, com revisão visual da abertura, retorno e reação. Verificar também troca oferta/demanda e desaparecimento da zona após fechamento além do limite. Localmente a busca de vídeos externos foi desativada.

## 18 dez 2026 · Desktop e identidade Pro

- Cabeçalho alinhado ao conteúdo e botão YouTube visível acima de 900 px. O menu móvel mantém o link. Pro compartilha o degradê de matter no menu, rodapé, seção da home e título da página Pro. Explore Pro usa borda em degradê. O cadastro gratuito mantém a cor sólida.
- Largura máxima de 1560 px em telas grandes. Quatro cartões por vez a partir de 1200 px. A animação fica entre colunas em notebooks e se estende à direita em telas de 1680 px ou mais.
- A imagem da análise no painel abre o gráfico integral. O restante do cartão abre a análise. Manter a imagem oculta com leituras reais de tendência conforme regra anterior.
- QA local em Chromium, 320 a 2560 px, com feed vazio e sem buscar vídeos externos. Testados menu, destino do YouTube, estilos Pro, ampliação, Escape e abertura da análise.
