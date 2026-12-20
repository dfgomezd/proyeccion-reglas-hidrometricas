"""Baja las lecturas diarias de las reglas del río Paraguay desde SIAGUA (MADES) y escribe datos/lecturas.json.
Lo corre la tarea programada de GitHub (.github/workflows/lecturas.yml); también se puede correr a mano: python3 scripts/actualizar_lecturas.py"""
import json, os, sys, time, urllib.request, datetime as dt
EST = {"bahia_negra": 6, "fuerte_olimpo": 5, "isla_margarita": 4, "vallemi": 7, "concepcion": 8, "puerto_antequera": 10, "rosario": 9, "asuncion": 12,
       "ita_enramada": 13, "villeta": 11, "alberdi": 15, "pilar": 16, "humaita": 14, "ciudad_del_este": 19, "coratei": 25, "panchito_lopez": 24, "paso_de_patria": 22, "ita_piru": 21, "yuty": 37, "villa_florida": 38}
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SAL = os.path.join(RAIZ, "datos", "lecturas.json")
viejo = json.load(open(SAL)) if os.path.exists(SAL) else {"estaciones": {}}
nuevo, fallas = {}, []
for k, i in EST.items():
    for intento in range(3):
        try:
            req = urllib.request.Request(f"https://siaguapy.mades.gov.py/historico-datos/{i}/data", headers={"User-Agent": "Mozilla/5.0"})
            d = json.load(urllib.request.urlopen(req, timeout=90))
            s = [[dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).strftime("%Y-%m-%d"), v] for t, v in (d.get("series_data") or d.get("nivel_data") or []) if v is not None]
            auto = d.get("measurement_method") == "automatic"   # en las automáticas los umbrales publicados no son de altura
            nuevo[k] = {"serie": s[-180:], "alerta": None if auto else d.get("alert"), "critico": None if auto else d.get("critical"), "desastre": None if auto else d.get("disaster")}
            break
        except Exception:
            time.sleep(5)
            if intento == 2: fallas.append(k); nuevo[k] = viejo["estaciones"].get(k)
json.dump({"actualizado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "fuente": "SIAGUA, MADES", "estaciones": nuevo}, open(SAL, "w"), ensure_ascii=False, separators=(",", ":"))
print("sin respuesta:", fallas or "ninguna")
sys.exit(1 if len(fallas) == len(EST) else 0)
