"""Static, bilingual HTML. All identifiers and credits are plain text."""

from html import escape


_STYLE = """
*{box-sizing:border-box}
:root{--ink:#122e3d;--muted:#486174;--sea:#00665d;--rule:#ceddda;--wash:#e0f4ed}
body{margin:0;background:#f5f8f7;color:var(--ink);font:16px/1.5 "Segoe UI",Arial,sans-serif;
     font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
main{width:min(100% - 48px,1000px);margin:0 auto;padding:30px 0 44px}
header,nav,.line,.head{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}
header{font-size:14px;margin-bottom:24px}
header strong{display:flex;align-items:center;gap:10px;font-size:17px}
.symbol{display:inline-block;position:relative;width:34px;height:22px}
.symbol:before,.symbol:after{content:"";position:absolute;inset:0 auto auto 0;border:3px solid var(--sea);
     width:16px;height:16px;border-radius:50%}
.symbol:after{left:12px;border-color:#138eaa}
header span,small,.note{color:var(--muted);font-size:14px}
header b{font-weight:400;border-left:1px solid var(--rule);padding-left:10px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,4vw,36px);line-height:1.2;letter-spacing:-.035em}
h2{font-size:21px;line-height:1.24;letter-spacing:-.02em}h3{font-size:16px}
bdi{white-space:pre-wrap;overflow-wrap:anywhere}
.label,th{font-weight:650;font-size:12px;letter-spacing:.06em;text-transform:uppercase}
.label{color:var(--sea);margin-bottom:6px}
.head{align-items:flex-end;margin:16px 0}
.threshold{font-size:15px;color:var(--muted)}
.threshold strong{color:var(--ink)}
.hero{background:#103746;color:white;padding:24px 30px;border-radius:14px;display:grid;
     grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:22px;align-items:center}
.hero .label{color:#9ce8cf}.winners{display:flex;align-items:center;flex-wrap:wrap;gap:6px 22px;
     font-weight:650;font-size:clamp(21px,3.1vw,32px);line-height:1.25}
.winners span{max-width:100%}.winners.many{font-size:18px;gap:8px 18px}
.plus{color:#9ce8cf;font-weight:400}.score{border-left:1px solid #50717a;padding-left:30px}
.score strong{font-size:30px;line-height:1.2}.score small{color:#b4eee0;font-size:16px}
.bar{margin-top:12px;height:7px;background:#54747c;border-radius:7px}
.bar div{height:100%;background:#78e6be;border-radius:7px}
.advice{margin:15px 0 24px;color:var(--muted)}.advice strong{color:var(--ink)}
.columns,.stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
section{border:1px solid var(--rule);background:#fff;padding:23px;border-radius:12px;min-width:0}
section p,details p{margin-top:10px}.columns section{padding-bottom:18px}
table{border-collapse:collapse;width:100%;table-layout:fixed;text-align:left;font-size:15px;margin:14px 0 10px}
th,td{padding:9px 8px;border-bottom:1px solid #e2eae8;vertical-align:middle}
th{font-size:11px;color:var(--muted);letter-spacing:.035em}
td:nth-child(n+3),th:nth-child(n+3){text-align:right}
tr.best td{background:var(--wash);font-weight:650;color:#005349}
tr.best td:first-child{box-shadow:inset 3px 0 var(--sea)}
.greedy{padding:14px 0 0;margin-top:16px;border-top:1px solid var(--rule)}
.greedy strong{font-size:18px}.greedy p{margin-top:4px}
.origin th:nth-child(1){width:32%}.origin th:nth-child(2){width:30%}
.origin tr.diff td{background:#fff1d9;color:#75400b}
.origin tr.none td{background:#f1f4f5;color:var(--muted)}
.simulation{margin-top:18px}
.stats{margin:16px 0 12px;padding:14px 18px;background:#eef4f7;border-radius:9px}
.stats strong{display:block;font-size:21px}.stats small{font-size:15px}
.scenarios .columns{margin-top:18px}
.scenarios .line{gap:8px;align-items:baseline}
.scenarios .line strong{font-size:19px}
.scenarios h3{font-size:18px}
.scenarios .stats{margin-top:0}
.scenario-row{border-top:1px solid var(--rule);padding:16px 0}
.scenario-row:last-child{padding-bottom:0}
.scenario-row:first-child{border:0;padding-top:0}
.scenario-row .bar{background:#e4efed;margin:8px 0}
.scenario-row .bar div{background:var(--sea)}
.scenario-row p{margin-top:5px}
.origin-list{padding-left:20px;margin:12px 0 0}
.origin-list li+li{margin-top:4px}
.seed{border-top:1px solid var(--rule);margin-top:18px;padding-top:15px;break-inside:avoid}
.seed .stats small{display:block}
.seed .line{margin-top:6px;gap:6px}
.modes th:nth-child(1){width:36%}.modes td:not(:first-child),.modes th:not(:first-child){text-align:right}
details{margin-top:16px}summary{cursor:pointer;font-weight:650;color:var(--sea)}
footer{border-top:1px solid var(--rule);margin-top:24px;padding-top:20px;font-size:14px}
footer small{display:block;margin-top:5px}nav{justify-content:flex-start;margin-top:17px}
a{font-weight:600;color:var(--sea);text-underline-offset:4px}code{font-size:12px}
a:focus-visible,summary:focus-visible{outline:3px solid #bc6400;outline-offset:4px}
@media(max-width:880px){.columns{grid-template-columns:1fr}}
@media(max-width:600px){
 main{width:calc(100% - 28px);padding-top:17px}header{gap:4px;margin-bottom:16px}header strong{font-size:15px}
 .hero,.stats{grid-template-columns:1fr;gap:16px}.hero{padding:20px}.head{gap:8px}
 .score{border-left:none;border-top:1px solid #50717a;padding:14px 0 0}
 section{padding:17px 13px}th,td{padding:9px 4px}th{font-size:10px}td{font-size:14px}
 .columns{gap:14px}.simulation{margin-top:14px}.stats{padding:12px}.advice{font-size:15px;margin-bottom:18px}
}
@media(max-width:380px){
 th,td{padding-inline:3px}th{letter-spacing:0}
 .origin th:nth-child(1){width:35%}.origin th:nth-child(2){width:25%}.origin th:nth-child(3){width:22%}
 .modes th:nth-child(1){width:33%}.modes th:nth-child(2){width:19%}.modes th:nth-child(3){width:27%}
}
@media print{
 @page{margin:15mm}
 body{background:white;font-size:11pt;print-color-adjust:exact}
 main{width:100%;padding:0}.columns{display:block}.columns section+section{margin-top:12px}
 .hero{background:white;color:var(--ink);border:1px solid #9eb4bd}
 .hero .label,.score small,.plus{color:var(--sea)}
 nav,.bar{display:none}h2,.head,thead{break-after:avoid}tr,.hero,.stats,.greedy,footer{break-inside:avoid}
}
"""


def _pair(sites, hero=False):
    joiner = ' <span class="plus">+</span> ' if hero else " + "
    return joiner.join(f"<bdi>{escape(site)}</bdi>" for site in sites)


def _percent(value, es):
    number = f"{value * 100:.2f}".rstrip("0").rstrip(".")
    return number.replace(".", ",") + " %" if es else number + "%"


def _pairs(data, t):
    greedy = data["greedy"]
    yield f"""<section><h2>{t("Todas las parejas", "All pairs")}</h2>
    <table aria-label="{t("Cobertura por pareja", "Pair coverage")}"><thead><tr>
    <th>{t("Sitio 1", "Site 1")}</th><th>{t("Sitio 2", "Site 2")}</th>
    <th>{t("Cubiertos", "Covered")}</th><th>{t("Brecha", "Gap")}</th></tr></thead><tbody id="pairs">"""
    for row in data["pairs"]:
        cls = ' class="best"' if row["gap"] == 0 else ""
        first, second = map(escape, row["sites"])
        yield (f'<tr{cls}><td><bdi>{first}</bdi></td><td><bdi>{second}</bdi></td>'
               f'<td>{row["coverage"]}</td><td>{row["gap"]}</td></tr>')
    yield f"""</tbody></table><p class="note">{t(
        "La brecha indica cuántos orígenes faltan para alcanzar el máximo. Cero identifica cada pareja óptima.",
        "The gap counts how many more origins are needed to reach the maximum. A zero marks each optimal pair.")}</p>
    <div class="greedy"><div class="label">{t("Selección voraz", "Greedy selection")}</div>
    <div class="line" id="greedy"><strong>{_pair(greedy["sites"])}</strong>
    <span>{greedy["coverage"]} / {data["origins"]} · {t("Brecha", "Gap")} {greedy["gap"]}</span></div>
    <p class="note">{t("En cada paso elige el sitio que suma más orígenes nuevos. En caso de empate usa el orden de entrada.",
        "Each step adds the site that reaches the most new origins. Input order breaks ties.")}</p></div></section>"""


def _origins(data, t):
    winners = [set(pair) for pair in data["exact"]]
    greedy = set(data["greedy"]["sites"])
    rows = data["origin_rows"]
    yield f"""<section><h2>{t("Detalle por origen", "Origin details")}</h2>
    <p class="note">{t("Cada ID cuenta una vez. La columna «Óptimas» indica cuántas parejas óptimas cubren ese origen.",
        "Each ID counts once. Optimal shows how many optimal pairs cover that origin.")}</p>"""
    if len(rows) > 16:
        yield f'<details><summary>{t("Ver todos los orígenes", "Show all origins")} ({len(rows)})</summary>'
    yield f"""<table class="origin" aria-label="{t("Sitios al alcance", "Reachable sites")}"><thead><tr>
    <th>{t("ID de origen", "Origin ID")}</th><th>{t("Al alcance", "In range")}</th>
    <th>{t("Óptimas", "Optimal")}</th><th>{t("Voraz", "Greedy")}</th></tr></thead><tbody id="origins">"""
    for row in rows:
        reach = row["reachable_sites"]
        hits = sum(not pair.isdisjoint(reach) for pair in winners)
        chosen = not greedy.isdisjoint(reach)
        differs = hits != (len(winners) if chosen else 0)
        cls = "none" if not reach else ("diff" if differs else "")
        sites = " · ".join(f"<bdi>{escape(key)}</bdi>" for key in reach) or t("Ninguno", "None")
        yield (f'<tr class="{cls}"><td><bdi>{escape(row["id"])}</bdi></td><td>{sites}</td>'
               f'<td>{hits} / {len(winners)}</td><td>{t("Sí", "Yes") if chosen else "No"}</td></tr>')
    yield "</tbody></table>"
    if len(rows) > 16:
        yield "</details>"
    yield f"""<p class="note">{t(
        "Solo cuentan las rutas con distancia menor o igual al umbral, sin redondear. Las rutas rechazadas o sin conexión quedan fuera.",
        "Only routed distances at or below the threshold qualify, without rounding. Rejected and unreachable routes are excluded.")}</p></section>"""


def _seed_results(data, t):
    es = data["language"] == "es"
    yield f"""<div class="greedy"><h3>{t("Resultados por semilla", "Results by seed")}</h3>
    <p class="note">{t(
        "Los intervalos de Wilson del 95 % describen la incertidumbre de muestreo de cada tasa. Cada denominador incluye todas las mediciones de esa semilla.",
        "Wilson 95% intervals describe sampling uncertainty for each rate. The denominator includes every shot for that seed.")}</p>"""
    for row in data["by_seed"]:
        yield f'<div class="seed"><h3>{t("Semilla", "Seed")} {row["seed"]}</h3><div class="stats">'
        for label, count, interval in ((t("Válidas", "Valid"), "valid", "valid_ci95"),
                                       (t("Óptimas", "Optimal"), "optimal_hits", "optimal_ci95")):
            lo, hi = row[interval]
            yield (f'<div>{label}<strong>{row[count]} / {row["shots"]} '
                   f'({_percent(row[count] / row["shots"], es)})</strong>'
                   f'<small>{_percent(lo, es)} – {_percent(hi, es)}</small></div>')
        yield "</div>"
        if not row["valid_modes"]:
            yield f'<p>{t("Sin parejas válidas. No hay moda ni brecha.", "No valid pair. Mode and gap are undefined.")}</p>'
        else:
            yield f'<div class="label">{t("Parejas válidas más frecuentes", "Most frequent valid pairs")}</div>'
        for mode in row["valid_modes"]:
            yield (f'<div class="line"><strong>{_pair(mode["sites"])}</strong>'
                   f'<span>{mode["count"]} {t("veces", "times")} · '
                   f'{t("Cobertura", "Coverage")} {mode["coverage"]} / {data["origins"]} · '
                   f'{t("Brecha", "Gap")} {mode["gap"]}</span></div>')
        yield "</div>"
    yield "</div>"


def _simulation(data, t):
    pooled = data["pooled"]
    es = data["language"] == "es"
    shots = pooled["shots"]
    yield f"""<section class="simulation">
    <div class="label">{t("Experimento local", "Local experiment")} · QAOA / Aer</div>
    <h2>{t("Resultados de la simulación", "Simulation results")}</h2>
    <div class="stats">"""
    for label, key in ((t("Selecciones de dos sitios", "Two-site outcomes"), "valid"),
                       (t("Aciertos del óptimo", "Optimal outcomes"), "optimal_hits")):
        yield (f'<div>{label}<strong>{pooled[key]} / {shots} '
               f'<small>({_percent(pooled[key] / shots, es)})</small></strong></div>')
    yield f"""</div><p class="note">{t(
        "Ambas tasas incluyen las mediciones inválidas en el total. Con una sola pareja elegida al azar entre todas las parejas posibles, la probabilidad de acertar el óptimo es",
        "Both rates include invalid measurements in the total. A uniform draw from all possible pairs has an optimal hit probability of")}
        {_percent(data["uniform_pairs"]["optimal_rate"], es)}.</p>"""
    if pooled["valid_modes"]:
        yield f"""<table class="modes"><thead><tr><th>{t("Parejas válidas más frecuentes", "Most frequent valid pairs")}</th>
        <th>{t("Veces", "Count")}</th><th>{t("Cubiertos", "Covered")}</th>
        <th>{t("Brecha", "Gap")}</th></tr></thead><tbody id="modes">"""
        for mode in pooled["valid_modes"]:
            yield (f'<tr><td>{_pair(mode["sites"])}</td><td>{mode["count"]}</td>'
                   f'<td>{mode["coverage"]}</td><td>{mode["gap"]}</td></tr>')
        yield "</tbody></table>"
    else:
        yield f'<p>{t("Sin parejas válidas. No hay moda ni brecha.", "No valid pair. Mode and gap are undefined.")}</p>'
    if data.get("by_seed"):
        yield from _seed_results(data, t)
    seeds = data["experiment"]["seeds"]
    yield f"""<p>{t("La pareja más frecuente puede perder cobertura. La simulación en CPU no demuestra ventaja cuántica.",
        "The most frequent pair can miss the optimum. CPU simulation does not establish quantum advantage.")}</p>
    <p class="note">{t("Semillas", "Seeds")} {", ".join(map(str, seeds))} ·
    {data["experiment"]["shots_per_seed"]} {t("mediciones por semilla", "shots per seed")}</p></section>"""


def _insight(data, t):
    """Point out a specific uncovered origin only if the statement holds for all ties."""
    unserved = [row["id"] for row in data["origin_rows"] if not row["reachable_sites"]]
    if len(unserved) == 1:
        key = f'<bdi>{escape(unserved[0])}</bdi>'
        return t(f"Ningún sitio está al alcance de {key}.", f"No site is in range of {key}.")
    if len(unserved) > 1:
        return t(f"Hay {len(unserved)} orígenes sin un sitio al alcance.",
                 f"{len(unserved)} origins have no site in range.")
    if data["greedy"]["gap"]:
        greedy = set(data["greedy"]["sites"])
        missed = [row for row in data["origin_rows"] if greedy.isdisjoint(row["reachable_sites"])]
        if len(missed) == 1 and len(data["exact"]) == 1:
            key = f'<bdi>{escape(missed[0]["id"])}</bdi>'
            return t(f"La pareja óptima cubre {key}, que queda fuera de la selección voraz.",
                     f"The optimal pair covers {key}, which the greedy pair misses.")
    return ""


def _distance(value, es):
    return (str(value).replace(".", ",") if es else str(value)) + " m"


def _thresholds(data, t):
    total = data["origins"]
    yield f"""<p class="advice">{t(
        "Cada fila muestra el máximo alcanzable con dos sitios. El cambio se mide frente a la fila anterior, en el orden solicitado.",
        "Each row shows the maximum reach of two sites. Changes refer to the previous row in the requested order.")}</p>
    <section id="thresholds">"""
    for row in data["rows"]:
        distance = _distance(row["threshold_m"], data["language"] == "es")
        score, delta = row["coverage"], row["coverage_delta"]
        yield (f'<div class="scenario-row"><div class="line"><h2>{distance}</h2>'
               f'<strong>{score} / {total} {t("orígenes", "origins")}</strong></div>'
               f'<div aria-hidden="true" class="bar"><div style="width:{100 * score / total:.2f}%"></div></div>')
        if delta is not None:
            change = (t("Cambian las parejas óptimas", "Optimal set changed") if row["pairs_changed"]
                      else t("Se mantienen las parejas óptimas", "Same optimal set"))
            yield f'<p class="note">{t("Cambio", "Change")} {delta:+d} · {change}</p>'
        yield f'<p class="label">{t("Parejas óptimas", "Optimal pairs")} ({len(row["optimal_pairs"])})</p>'
        for pair in row["optimal_pairs"]:
            yield f'<div><strong>{_pair(pair)}</strong></div>'
        yield "</div>"
    yield "</section>"


def _alternatives(data, t):
    threshold = _distance(data["threshold_m"], data["language"] == "es")
    optimum, total = data["optimal_coverage"], data["origins"]
    yield (f'<p class="advice"><strong>{threshold} · {t("Máximo", "Maximum")} {optimum} / {total}.</strong> '
           + t("La brecha cuenta los orígenes que faltan para alcanzar ese máximo.",
               "The gap counts the additional origins needed to reach that maximum.") + '</p>')
    yield '<div class="hero" id="alternatives">'
    for key, label in (("pair_a", "A"), ("pair_b", "B")):
        pair = data[key]
        yield (f'<div><div class="label">{t("Opción", "Option")} {label}</div>'
               f'<div class="winners many"><span>{_pair(pair["sites"], True)}</span></div>'
               f'<p>{t("Cobertura", "Coverage")} {pair["coverage"]} / {total} · '
               f'{t("Brecha", "Gap")} {pair["gap"]}</p></div>')
    yield f'</div><div class="head"><h2>{t("Al cambiar de A a B", "Switching from A to B")}</h2></div><div class="columns">'
    for key, label in (("gained", t("Ganan cobertura", "Gained coverage")),
                       ("lost", t("Pierden cobertura", "Lost coverage")),
                       ("retained", t("Conservan cobertura", "Covered by both")),
                       ("excluded", t("Siguen fuera", "Outside both"))):
        ids = data[key]
        yield f'<section id="{key}"><h3>{label} · {len(ids)}</h3>'
        if ids:
            if len(ids) > 16:
                yield f'<details><summary>{t("Ver identificadores", "Show identifiers")}</summary>'
            yield '<ul class="origin-list">'
            for origin in ids:
                yield f'<li><bdi>{escape(origin)}</bdi></li>'
            yield "</ul>"
            if len(ids) > 16:
                yield "</details>"
        yield "</section>"
    yield "</div>"


def render(data):
    """Stream the report so large origin tables need no second HTML copy."""
    es = data["language"] == "es"

    def t(spanish, english):
        return spanish if es else english

    title = t("Cobertura de dos sitios", "Two-site coverage")
    name = escape(data["name"])
    if data["name"] == data["synthetic_fixture"] == "greedy-trap":
        title = t("Ejemplo sintético", "Synthetic example") + " · " + name
        name = t("¿Qué dos sitios cubren más orígenes?", "Which two sites cover the most origins?")
    op = data.get("operation")
    if op in ("thresholds", "alternatives"):
        name = escape(data["name"])
        title = (t("Cobertura por distancia", "Coverage by distance") if op == "thresholds"
                 else t("Comparación de alternativas", "Alternative comparison"))
    yield f"""<!doctype html>
<html lang="{data["language"]}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{name} · {title} · Quantum MCP</title><style>{_STYLE}</style></head>
<body><main><header><strong><i class="symbol" aria-hidden="true"></i>Polisplexity <b>Quantum MCP</b></strong>
<span>{t("Análisis local", "Local analysis")} · v{escape(data["version"])}</span></header>
<div class="head"><div><div class="label">{title}</div><h1><bdi>{name}</bdi></h1></div>"""
    if op in ("thresholds", "alternatives"):
        yield f"""<div class="threshold">{len(data["sites"])} {t("sitios", "sites")} ·
        {t("Cálculo clásico exacto", "Exact classical solution")}</div></div><div class="scenarios">"""
        yield from (_thresholds if op == "thresholds" else _alternatives)(data, t)
        yield f"""</div><p class="advice">{t(
            "Cada origen cuenta una vez. Solo se consideran rutas con distancia menor o igual al umbral, sin redondear.",
            "Each origin counts once. Only routed distances at or below the threshold qualify, without rounding.")}</p>"""
    else:
        yield from _decision(data, t, es)
    yield from _footer(data, t)


def _decision(data, t, es):
    n = len(data["exact"])
    label = (t("Pareja óptima", "Optimal pair") if n == 1
             else f'{n} {t("parejas empatadas en el óptimo", "pairs tied for best coverage")}')
    score, total = data["optimum"], data["origins"]
    threshold = _distance(data["threshold_m"], es)
    yield f"""<div class="threshold">{len(data["sites"])} {t("sitios", "sites")} ·
{t("Umbral", "Threshold")} <strong>{threshold}</strong></div></div>
<div class="hero"><div><div class="label">{label}</div>
<div class="winners{' many' if n > 2 else ''}">"""
    for pair in data["exact"]:
        yield f'<span>{_pair(pair, True)}</span>'
    yield f"""</div></div><div class="score">
    <div class="label">{t("Orígenes cubiertos", "Origins covered")}</div>
    <div class="line"><strong>{score} / {total}</strong><small>{_percent(score / total, es)}</small></div>
    <div aria-hidden="true" class="bar"><div style="width:{100 * score / total:.2f}%"></div></div></div></div>
    <p class="advice"><strong>{_insight(data, t)}</strong> {t(
        "Para encontrar el máximo basta comparar todas las parejas con el método clásico. Cada origen tiene el mismo peso.",
        "Classical enumeration of all pairs suffices to find the maximum. Each origin carries equal weight.")}</p>
    <div class="columns">"""
    yield from _pairs(data, t)
    yield from _origins(data, t)
    yield "</div>"
    if data["pooled"] is not None:
        yield from _simulation(data, t)


def _footer(data, t):
    yield f"""<footer><h3>{t("Origen de los datos", "Data source")}</h3>
    <p><bdi>{escape(data["source"])}</bdi></p>
    <nav><a href="report.json">{t("Abrir resultados", "Open results")} (JSON)</a>
    <a href="receipt.json">{t("Abrir recibo", "Open receipt")} (JSON)</a></nav>
    <small>{t("El informe incluye identificadores y el recibo contiene la matriz completa. Revisa los datos antes de compartirlos.",
        "This report includes identifiers and the receipt contains the full matrix. Review the data before sharing.")}</small>
    <details><summary>{t("Huellas de verificación", "Verification digests")}</summary>
    <p>{t("Entrada", "Input")} · SHA-256<br><code>{data.get("request_sha256", data["input_sha256"])}</code></p>
    <p>{t("Recibo", "Receipt")} · SHA-256<br><code>{data["receipt_sha256"]}</code></p></details>
    </footer></main></body></html>"""
