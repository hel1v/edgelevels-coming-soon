---
# ============================================================
#  MODELO DE ANÁLISE. Copie esta pasta, renomeie e preencha.
#  Nome da pasta sugerido: 2026-12-14-eurusd-h4
#  Pastas que começam com _ são ignoradas pelo site.
#  Coloque o print na mesma pasta com o nome chart.png
# ============================================================

symbol: EURUSD
timeframe: H4
published: 2026-12-14 08:00      # data e hora UTC em que você publicou
direction: long                  # long (demand) ou short (supply)
status: active                   # active | triggered | worked | failed | cancelled | expired

zone:
  top: 1.0842
  bottom: 1.0815
invalidation: 1.0808             # o stop: abaixo da zona (long) ou acima (short)
target: 1.0910                   # o build recusa RR menor que 1:2
# entry: 1.0842                  # opcional. Padrão: topo da zona (long) / fundo (short)

criteria:                        # os 5 têm que ser true, senão não é Edge Level
  imbalance: true
  structure_break: true
  fresh: true
  daily_aligned: true
  clear_invalidation: true

summary: "One line for the card and for Google. Under 220 characters."
youtube:                         # opcional: link do vídeo ou o id de 11 caracteres
chart: chart.png
chart_after:                     # opcional: print de como terminou, ex. chart-after.png
draft: false                     # true = não aparece no site

updates:                         # nunca edite o texto original; acrescente aqui
#  - date: 2026-12-16 13:00
#    status: triggered
#    note: "Price tapped the zone."
#  - date: 2026-12-18 09:00
#    status: worked
#    note: "Target reached. +2.5R on the idea."
---
Write the reasoning here, in plain English. Short paragraphs.

**The move:** what left the zone and why it matters.

**Structure:** which swing broke.

**The bigger picture:** what the Daily is doing.

**Where it's wrong:** what kills the idea.
