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
