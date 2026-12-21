"""Pasa las lecturas de datos/lecturas.json a la capa alojada de ArcGIS Online que usa el dashboard:
actualiza los puntos de las reglas (última lectura, fecha, cota, superficie, estado y semáforo) y la tabla de lecturas diarias.
Lo corre la tarea programada de GitHub después de actualizar_lecturas.py. Necesita las variables ARCGIS_CLIENT_ID y
ARCGIS_CLIENT_SECRET (secretos del repositorio: credenciales de OAuth 2.0 para aplicaciones, con permiso de edición
sobre el ítem) o, en su lugar, ARCGIS_API_KEY; sin ellas solo muestra lo que cambiaría."""
import json, os, sys, urllib.request, urllib.parse, datetime as dt
ITEM = "c00905e3abf341e2b795f50de09b4cde"
PORTAL = "https://www.arcgis.com/sharing/rest"
KEY = os.environ.get("ARCGIS_API_KEY", "").strip()
CID, CSEC = os.environ.get("ARCGIS_CLIENT_ID", "").strip(), os.environ.get("ARCGIS_CLIENT_SECRET", "").strip()
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = json.load(open(os.path.join(RAIZ, "datos", "estaciones.json")))["estaciones"]
LEC = json.load(open(os.path.join(RAIZ, "datos", "lecturas.json")))["estaciones"]


def interp(x, xs, ys):
    if x <= xs[0]: return ys[0]
    if x >= xs[-1]: return ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]: return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1])


def lista(e):
    """Niveles de la lista del dashboard: metros enteros, como mucho los 10 más altos (hasta 15 m). La lista desplegable
    muestra 10 opciones sin desplazar; el personal del MADES no tiene que buscar opciones escondidas."""
    return [x for x in e["niveles"] if float(x).is_integer()][-10:]


# Valores deseados (misma lógica que Panel/scripts/02_capas_arcgis.py)
reglas, serie = {}, {}
for e in E:
    l = LEC.get(e["id"]) or {}
    s = l.get("serie") or e["serie"]; f, v = s[-1]
    u = {k: l.get(k, e["umbrales"][k]) for k in ("alerta", "critico", "desastre")}
    est = next((n for k, n in (("desastre", "Desastre"), ("critico", "Crítico"), ("alerta", "Alerta")) if u[k] is not None and v >= u[k]), "Normal o sin umbral")
    # Semáforo con los umbrales de SIAGUA; sin umbrales publicados (o estación automática) queda en blanco.
    sem = {"Desastre": "🔴 Desastre", "Crítico": "🟠 Crítico", "Alerta": "🟡 Alerta"}.get(est) or ("🟢 Normal" if u["alerta"] is not None else "⚪ Sin umbral")
    reglas[e["id"]] = dict(lectura=v, fecha=f, cota_agua=round(e["cero"] + v, 2), ha_actual=round(interp(v, e["niveles"], e["ha"])), estado=est, semaforo=sem, metodo=(e["metodo"] + " " + e["nota"]).strip()[:1000], **u)
    serie[e["id"]] = {(e["id"], d): (e["nombre"], x) for d, x in s[-180:]}

if not KEY and CID and CSEC:   # token de aplicación (dura 2 semanas; se pide uno nuevo en cada corrida)
    t = json.load(urllib.request.urlopen(urllib.request.Request(f"{PORTAL}/oauth2/token", data=urllib.parse.urlencode(
        dict(client_id=CID, client_secret=CSEC, grant_type="client_credentials", f="json")).encode()), timeout=60))
    if "access_token" not in t: sys.exit(f"ArcGIS no entregó el token: {t.get('error', t)}")
    KEY = t["access_token"]
if not KEY:
    for k, r in reglas.items(): print(f"{k:18s} {r['fecha']} {r['lectura']:6.2f} m  {r['ha_actual']:6d} ha  {r['estado']}")
    print("Sin credenciales de ArcGIS: no se cambió nada."); sys.exit(0)


def rest(url, **p):
    p.update(f="json", token=KEY)
    url = urllib.parse.quote(url, safe=":/%")   # el nombre del servicio lleva tildes
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(p).encode()), timeout=180))
    if "error" in r: sys.exit(f"ArcGIS respondió con error en {url.rsplit('/', 2)[-2:]}: {r['error']}")
    return r


def consultar(url, campos):
    filas, off = [], 0
    while True:
        r = rest(f"{url}/query", where="1=1", outFields=campos, returnGeometry="false", resultOffset=off, resultRecordCount=1000, orderByFields="OBJECTID")
        filas += [x["attributes"] for x in r["features"]]; off += len(r["features"])
        if not r.get("exceededTransferLimit") or not r["features"]: return filas


def editar(url, adds=(), updates=(), deletes=()):
    for i in range(0, max(len(adds), len(updates), len(deletes)), 500):
        a, u, d = adds[i:i + 500], updates[i:i + 500], deletes[i:i + 500]
        if not (a or u or d): continue
        r = rest(f"{url}/applyEdits", adds=json.dumps(list(a)), updates=json.dumps(list(u)), deletes=",".join(map(str, d)))
        malos = [x for k in ("addResults", "updateResults", "deleteResults") for x in r.get(k, []) if not x.get("success")]
        if malos: sys.exit(f"Ediciones rechazadas: {malos[:3]}")


svc = rest(f"{PORTAL}/content/items/{ITEM}")["url"]
info = rest(svc)
capas = {c["name"].lower(): c["id"] for c in info.get("layers", []) + info.get("tables", [])}
idr = next(i for n, i in capas.items() if "regla" in n); idl = next(i for n, i in capas.items() if "lectura" in n)

# Franjas y localidades: reescribe los polígonos y los puntos de las estaciones pedidas (ARCGIS_FRANJAS=asuncion,concepcion) desde datos/<estacion>.geojson
import math
def merc(x, y): return [round(x * 20037508.342789244 / 180, 2), round(math.log(math.tan((90 + y) * math.pi / 360)) * 6378137, 2)]
def anillos(g):
    out = []
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        for j, ring in enumerate(poly):
            pts = [merc(x, y) for x, y in ring]
            a = sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))   # > 0: antihorario
            if (j == 0) == (a > 0): pts.reverse()   # ArcGIS: exterior horario, huecos antihorarios
            out.append(pts)
    return out
for k in [x.strip() for x in os.environ.get("ARCGIS_FRANJAS", "").split(",") if x.strip()]:
    idf = next(i for n, i in capas.items() if "franja" in n); nombre = next(e["nombre"] for e in E if e["id"] == k)
    gj = json.load(open(os.path.join(RAIZ, "datos", f"{k}.geojson")))
    nuevas = [{"attributes": {"estacion": k, "nombre": nombre, "lectura": f["properties"]["lectura"], "tipo": "Cauce en aguas bajas" if f["properties"]["lectura"] < 0 else "Bajo agua"},
               "geometry": {"rings": anillos(f["geometry"]), "spatialReference": {"wkid": 102100}}} for f in gj["features"]]
    antes = rest(f"{svc}/{idf}/query", where=f"estacion='{k}'", returnCountOnly="true")["count"]
    rest(f"{svc}/{idf}/deleteFeatures", where=f"estacion='{k}'")
    for i in range(0, len(nuevas), 100): editar(f"{svc}/{idf}", adds=nuevas[i:i + 100])
    print(f"ArcGIS: franjas de {k} reescritas ({antes} → {len(nuevas)}).")
    # Mancha completa por nivel (para la lista de niveles del dashboard, que filtra por igualdad): unión de las franjas
    # con lectura entre 0 y el nivel, en los niveles calculados de la regla. Bordes suavizados (±7 m) y simplificados (7 m)
    # para que pese menos; lleva acumulado = nivel y lectura vacía, así no se mezcla con las franjas.
    from shapely.geometry import shape, Polygon, MultiPolygon
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union
    import shapely
    e = next(x for x in E if x["id"] == k)
    fr = [(f["properties"]["lectura"], shapely.transform(shape(f["geometry"]), lambda c: [merc(x, y) for x, y in c]))
          for f in gj["features"] if f["properties"]["lectura"] >= 0]
    acum = []
    for n in lista(e):
        geoms = [g for l, g in fr if l <= n]
        if not geoms: continue
        u = unary_union(geoms).buffer(7, join_style=1).buffer(-7, join_style=1).simplify(7)
        polys = [p for p in (u.geoms if hasattr(u, "geoms") else [u]) if isinstance(p, Polygon) and not p.is_empty]
        rings = [[[round(x, 1), round(y, 1)] for x, y in r.coords] for p in polys for p in [orient(p, -1.0)] for r in [p.exterior, *p.interiors]]
        if rings: acum.append({"attributes": {"estacion": k, "nombre": nombre, "lectura": None, "tipo": "Bajo agua", "acumulado": n},
                               "geometry": {"rings": rings, "spatialReference": {"wkid": 102100}}})
    for i in range(0, len(acum), 5): editar(f"{svc}/{idf}", adds=acum[i:i + 5])
    print(f"ArcGIS: {len(acum)} manchas acumuladas de {k}.")
    # localidades de la misma estación (% bajo agua por lectura), desde estaciones.json
    idq = next(i for n, i in capas.items() if "localidad" in n); e = next(x for x in E if x["id"] == k)
    pts = [{"attributes": dict(estacion=k, localidad=q["nombre"], distrito=q["distrito"], lectura=n, pct=p, ha_localidad=q["ha"]),
            "geometry": dict(zip(("x", "y"), merc(q["lon"], q["lat"])), spatialReference={"wkid": 102100})}
           for q in e["localidades"] for n, p in zip(e["niveles"], q["pct"]) if p >= 0.5]
    antes = rest(f"{svc}/{idq}/query", where=f"estacion='{k}'", returnCountOnly="true")["count"]
    rest(f"{svc}/{idq}/deleteFeatures", where=f"estacion='{k}'")
    editar(f"{svc}/{idq}", adds=pts)
    print(f"ArcGIS: localidades de {k} reescritas ({antes} → {len(pts)}).")

# Reglas: un punto por estación
upd = []
for a in consultar(f"{svc}/{idr}", "OBJECTID,estacion,lectura,fecha,estado,semaforo,metodo"):
    r = reglas.get(a["estacion"])
    if r and (os.environ.get("ARCGIS_FORZAR") == "1" or any(a.get(k) != r[k] for k in ("lectura", "fecha", "estado", "semaforo", "metodo"))):
        upd.append({"attributes": {"OBJECTID": a["OBJECTID"], **r}})
editar(f"{svc}/{idr}", updates=upd)

# Lecturas diarias: últimos 180 días de cada estación
dia = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
ms = lambda d: int(dt.datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
quiero = {k: v for s in serie.values() for k, v in s.items()}
hay = {}
for a in consultar(f"{svc}/{idl}", "OBJECTID,estacion,fecha,lectura"):
    k = (a["estacion"], dia(a["fecha"])) if a["fecha"] is not None else None
    if k in hay or k not in quiero: hay.setdefault(("borrar", a["OBJECTID"]), a["OBJECTID"])
    else: hay[k] = a
borrar = [v for k, v in hay.items() if k[0] == "borrar"]
cambiar = [{"attributes": {"OBJECTID": hay[k]["OBJECTID"], "lectura": v[1]}} for k, v in quiero.items() if k in hay and hay[k]["lectura"] != v[1]]
nuevas = [{"attributes": {"estacion": k[0], "nombre": v[0], "fecha": ms(k[1]), "lectura": v[1]}} for k, v in quiero.items() if k not in hay]
editar(f"{svc}/{idl}", adds=nuevas, updates=cambiar, deletes=borrar)
print(f"ArcGIS: {len(upd)} reglas actualizadas; lecturas: {len(nuevas)} nuevas, {len(cambiar)} corregidas, {len(borrar)} borradas.")

# Superficie: tabla que traduce lectura → cota del agua (cero + lectura) cada 1 cm, de -1 a 40 m (rango del selector).
# Las hectáreas se interpolan solo dentro del rango calculado de cada regla; fuera de él quedan vacías.
# Se reescribe solo si cambia la cantidad de filas o si ARCGIS_SUPERFICIE=1 (por ejemplo, tras cambiar un cero).
ids = next((i for n, i in capas.items() if "superficie" in n), None)
if ids is not None:
    sup = []
    for e in E:
        lo, hi = e["niveles"][0], e["niveles"][-1]
        for c in range(-100, 4001):
            n = c / 100
            sup.append({"attributes": dict(estacion=e["id"], nombre=e["nombre"], lectura=n, cota_agua=round(e["cero"] + n, 2),
                                           ha=round(interp(n, e["niveles"], e["ha"])) if lo <= n <= hi else None,
                                           # texto de la lista de niveles del dashboard: solo en los niveles calculados (cada 25 cm)
                                           nivel=(f"{n:.0f} m") if n in lista(e) else None,
                                           # viviendas (puntos del Censo 2022, INE), locales educativos y puestos de salud bajo agua;
                                           # solo para las reglas que los tienen calculados (Panel/scripts/03_viviendas_bajo_agua.py)
                                           **{k: (round(interp(n, e["niveles"], e[k])) if k in e and lo <= n <= hi else None)
                                              for k in ("viviendas", "educativos", "salud")})})
    hay = rest(f"{svc}/{ids}/query", where="1=1", returnCountOnly="true")["count"]
    if hay != len(sup) or os.environ.get("ARCGIS_SUPERFICIE") == "1":
        rest(f"{svc}/{ids}/deleteFeatures", where="1=1")
        editar(f"{svc}/{ids}", adds=sup)
        print(f"ArcGIS: superficie reescrita ({hay} → {len(sup)} filas).")
