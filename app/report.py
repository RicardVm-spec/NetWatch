"""Genera el reporte PDF: dispositivos, salud general y diagrama de la topología."""
import io, math, time
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.graphics.shapes import Drawing, Line, Rect, String, Circle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from . import status

TXT = {
 "es": dict(title="Reporte de NetWatch", generated="Generado el", summary="Resumen general", devices="Dispositivos monitoreados",
  s_devices="Dispositivos", s_conn="Conectados", s_prob="Con problemas", s_lost="Sin conexión", s_never="Nunca respondieron", s_alerts="Alertas activas",
  health="Salud de interfaces", pct="de las interfaces están en up/up", pct_none="Sin datos de interfaces todavía", of="de",
  b_upup="up/up (activas)", b_updown="Habilitadas pero caídas", b_admin="Deshabilitadas (shutdown)", b_nodata="Sin datos (equipo sin conexión)",
  c_dev="Dispositivo", c_ip="IP", c_state="Estado", c_if="Interfaces", c_upup="up/up", c_pct="% up/up", c_prob="Alertas", c_up="Tiempo activo",
  st_green="Conectado", st_yellow="Con problemas", st_red="Sin conexión", st_gray="Sin datos", st_never="Nunca respondió", none="No hay dispositivos registrados.",
  topo="Topología de red", topo_sub="Descubierta con vecinos CDP al momento de generar el reporte.", topo_empty="Aún no se han descubierto vecinos CDP.",
  l_green="Conectado", l_yellow="Con problemas", l_red="Sin conexión", l_gray="Sin datos / no monitoreado", d="d", h="h", m="min"),
 "en": dict(title="NetWatch Report", generated="Generated on", summary="Overall summary", devices="Monitored devices",
  s_devices="Devices", s_conn="Connected", s_prob="With problems", s_lost="Connection lost", s_never="Never responded", s_alerts="Active alerts",
  health="Interface health", pct="of interfaces are up/up", pct_none="No interface data yet", of="of",
  b_upup="up/up (active)", b_updown="Enabled but down", b_admin="Disabled (shutdown)", b_nodata="No data (device offline)",
  c_dev="Device", c_ip="IP", c_state="Status", c_if="Interfaces", c_upup="up/up", c_pct="% up/up", c_prob="Alerts", c_up="Uptime",
  st_green="Connected", st_yellow="Has problems", st_red="Connection lost", st_gray="No data", st_never="Never responded", none="No devices registered.",
  topo="Network topology", topo_sub="Discovered through CDP neighbors at the time the report was generated.", topo_empty="No CDP neighbors discovered yet.",
  l_green="Connected", l_yellow="Has problems", l_red="Connection lost", l_gray="No data / not monitored", d="d", h="h", m="min"),
}
COL = {"green": colors.HexColor("#2f7d4f"), "yellow": colors.HexColor("#b7791f"), "red": colors.HexColor("#b42318"), "gray": colors.HexColor("#7a8a96")}
INK, MUTE, LINE = colors.HexColor("#16232e"), colors.HexColor("#5d6f7c"), colors.HexColor("#d3dce3")

def _uptime(s, T):
    if s is None: return "-"
    d, h, m = int(s // 86400), int(s % 86400 // 3600), int(s % 3600 // 60)
    return f"{d} {T['d']} {h} {T['h']}" if d else f"{h} {T['h']} {m} {T['m']}" if h else f"{m} {T['m']}"

_SHORT = [("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"), ("FastEthernet", "Fa"), ("Port-channel", "Po"), ("Ethernet", "Eth")]
def _short(p):
    p = str(p or "")[:22]
    for long, short in _SHORT:
        if p.lower().startswith(long.lower()):
            return short + p[len(long):]
    return p

def _positions(nodes, links, given):
    pos = {}
    if given and all(n["id"] in given for n in nodes):
        pos = {k: (float(v["x"]), float(v["y"])) for k, v in given.items() if k in {n["id"] for n in nodes}}
    else:  # sin posiciones de la pantalla: círculo simple
        for i, n in enumerate(nodes):
            a = 2 * math.pi * i / max(len(nodes), 1)
            pos[n["id"]] = (500 + 300 * math.cos(a), 280 + 180 * math.sin(a))
    return pos

def _topology_drawing(topo, given, width, height, T):
    nodes, links = topo["nodes"], topo["links"]
    dr = Drawing(width, height)
    dr.add(Rect(0, 0, width, height, strokeColor=LINE, fillColor=colors.white, rx=6, ry=6))
    if not nodes:
        return dr
    pos = _positions(nodes, links, given)
    nw, nh, pad, legend = 150, 44, 16, 26
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    area_w, area_h = width - 2 * pad - nw, height - 2 * pad - nh - legend
    s = min(area_w / max(maxx - minx, 1), area_h / max(maxy - miny, 1), 1.6)  # misma escala en X e Y
    cx, cy = width / 2, legend + pad + nh / 2 + area_h / 2
    midx, midy = (minx + maxx) / 2, (miny + maxy) / 2
    P = {k: (cx + (x - midx) * s, cy - (y - midy) * s) for k, (x, y) in pos.items()}  # en PDF la Y crece hacia arriba
    labels = []
    for l in links:
        if l["a"] in P and l["b"] in P:
            (x1, y1), (x2, y2) = P[l["a"]], P[l["b"]]
            dr.add(Line(x1, y1, x2, y2, strokeColor=MUTE, strokeWidth=1.4))
            ln = max(math.hypot(x2 - x1, y2 - y1), 1)
            for (px, py, qx, qy, txt) in ((x1, y1, x2, y2, l["a_port"]), (x2, y2, x1, y1, l["b_port"])):
                t = min(.42, 78 / ln)
                lx_, ly_ = px + (qx - px) * t, py + (qy - py) * t
                txt = _short(txt); w = len(txt) * 3.6 + 6
                labels.append((lx_, ly_, txt, w))
    for n in nodes:
        x, y = P[n["id"]]; c = COL.get(n.get("health"), COL["gray"])
        r = Rect(x - nw / 2, y - nh / 2, nw, nh, rx=7, ry=7, fillColor=colors.white, strokeColor=c, strokeWidth=1.8)
        if not n.get("monitored"): r.strokeDashArray = [4, 3]
        dr.add(r)
        dr.add(Circle(x + nw / 2 - 10, y + nh / 2 - 10, 3.5, fillColor=c, strokeColor=c))
        dr.add(String(x, y + 3, (n["label"] or "")[:24], fontName="Helvetica-Bold", fontSize=9, fillColor=INK, textAnchor="middle"))
        dr.add(String(x, y - 11, n.get("ip") or "", fontName="Helvetica", fontSize=7.5, fillColor=MUTE, textAnchor="middle"))
    for lx_, ly_, txt, w in labels:  # encima de los cuadros para que siempre se lean
        dr.add(Rect(lx_ - w / 2, ly_ - 4, w, 10, fillColor=colors.white, strokeColor=None))
        dr.add(String(lx_, ly_ - 1.5, txt, fontName="Helvetica", fontSize=7, fillColor=MUTE, textAnchor="middle"))
    lx = 14
    for key in ("green", "yellow", "red", "gray"):
        dr.add(Circle(lx + 4, 12, 4, fillColor=COL[key], strokeColor=COL[key]))
        dr.add(String(lx + 12, 9, T["l_" + key], fontName="Helvetica", fontSize=7.5, fillColor=INK))
        lx += 24 + len(T["l_" + key]) * 4.3
    return dr

def build_pdf(lang="es", positions=None):
    T = TXT.get(lang, TXT["es"])
    data, topo = status.summary(), status.topology()
    tot = data["totals"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.5*cm, rightMargin=1.5*cm, topMargin=1.4*cm, bottomMargin=1.4*cm,
                            title=T["title"], author="NetWatch")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=INK, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, textColor=INK, spaceBefore=12, spaceAfter=6)
    sm = ParagraphStyle("sm", parent=ss["Normal"], fontName="Helvetica", fontSize=9, textColor=MUTE)
    W = landscape(A4)[0] - 3 * cm
    story = [Paragraph(T["title"], h1), Paragraph(f"{T['generated']} {time.strftime('%Y-%m-%d %H:%M', time.localtime(data['generated']))}", sm), Paragraph(T["summary"], h2)]

    cards = [(T["s_devices"], tot["devices"], INK), (T["s_conn"], tot["connected"], COL["green"]), (T["s_prob"], tot["with_problems"], COL["yellow"]),
             (T["s_lost"], tot["lost"], COL["red"]), (T["s_never"], tot["never"], COL["gray"]), (T["s_alerts"], tot["active_problems"], COL["yellow"])]
    num = ParagraphStyle("n", fontName="Helvetica-Bold", fontSize=20, leading=24)
    lab = ParagraphStyle("l", fontName="Helvetica", fontSize=8.5, textColor=MUTE)
    t = Table([[Paragraph(f'<font color="{c.hexval().replace("0x", "#")}">{v}</font>', num) for _, v, c in cards], [Paragraph(l, lab) for l, _, _ in cards]], colWidths=[W / 6] * 6)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .6, LINE), ("INNERGRID", (0, 0), (-1, -1), .4, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, 1), (-1, 1), 8)]))
    story += [t, Paragraph(T["health"], h2)]
    if tot["percent"] is None:
        story.append(Paragraph(T["pct_none"], sm))
    else:
        big = ParagraphStyle("b", fontName="Helvetica-Bold", fontSize=26, leading=32, textColor=COL["green"] if tot["percent"] >= 80 else COL["yellow"] if tot["percent"] >= 50 else COL["red"])
        story.append(Table([[Paragraph(f"{tot['percent']}%", big), Paragraph(f"{T['pct']} ({tot['up_up']} {T['of']} {tot['interfaces']})", ParagraphStyle("p", fontName="Helvetica", fontSize=11, textColor=INK))]],
                           colWidths=[3.2*cm, W - 3.2*cm], style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE")], hAlign="LEFT"))
        br = Table([[T["b_upup"], tot["up_up"]], [T["b_updown"], tot["up_down"]], [T["b_admin"], tot["admin_down"]], [T["b_nodata"], tot["no_data"]]], colWidths=[7*cm, 2*cm], hAlign="LEFT")
        br.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9), ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("LINEBELOW", (0, 0), (-1, -2), .3, LINE)]))
        story += [Spacer(1, 8), br]

    story += [Paragraph(T["devices"], h2)]
    if not data["devices"]:
        story.append(Paragraph(T["none"], sm))
    else:
        head = [T["c_dev"], T["c_ip"], T["c_state"], T["c_if"], T["c_upup"], T["c_pct"], T["c_prob"], T["c_up"]]
        rows = [head]; styles = []
        for i, d in enumerate(data["devices"], 1):
            label = T["st_never"] if d["status"] == "never" else T["st_" + d["health"]]
            rows.append([d["name"] or d["host"], d["host"], label, d["total"], d["up_up"], "-" if d["percent"] is None else f"{d['percent']}%", d["problems"], _uptime(d["uptime"], T)])
            styles.append(("TEXTCOLOR", (2, i), (2, i), COL[d["health"]])); styles.append(("FONT", (2, i), (2, i), "Helvetica-Bold", 9))
        dt = Table(rows, colWidths=[W*.22, W*.14, W*.17, W*.08, W*.08, W*.09, W*.08, W*.14], repeatRows=1)
        dt.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9), ("TEXTCOLOR", (0, 0), (-1, 0), MUTE), ("TEXTCOLOR", (0, 1), (1, -1), INK),
                                ("LINEBELOW", (0, 0), (-1, -1), .3, LINE), ("ALIGN", (3, 0), (6, -1), "RIGHT"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)] + styles))
        story.append(dt)

    story += [PageBreak(), Paragraph(T["topo"], h2), Paragraph(T["topo_sub"], sm), Spacer(1, 6)]
    if topo["links"]:
        story.append(_topology_drawing(topo, positions, W, 12.4 * cm, T))
    else:
        story.append(Paragraph(T["topo_empty"], sm))

    def footer(c, d):
        c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(MUTE)
        c.drawString(1.5*cm, .8*cm, "NetWatch"); c.drawRightString(landscape(A4)[0] - 1.5*cm, .8*cm, str(d.page)); c.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
