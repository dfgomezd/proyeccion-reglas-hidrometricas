# Ríos de Paraguay: proyección topográfica del nivel en las reglas hidrométricas

Panel web: superficie que quedaría bajo agua según la lectura de cada regla hidrométrica de los ríos Paraguay, Paraná y Tebicuary, proyectada sobre el terreno.
Elaboración propia, diciembre de 2026. No es un producto oficial ni una alerta.

## Contenido
- `index.html`: el panel (MapLibre GL, sin servidor).
- `datos/<estacion>.geojson`: manchas por franja de lectura. Campo `lectura` (m en la regla): el polígono queda bajo agua cuando la regla marca ese valor o más; `lectura = -1` es el cauce en aguas bajas. Para un nivel L se muestran los polígonos con `lectura <= L`.
- Reglas: 20 de SIAGUA (ríos Paraguay, Paraná y Tebicuary). Las no incluidas y el motivo figuran en `datos/estaciones.json` (`no_incluidas`).
- `datos/estaciones.json`: por estación, cero de la regla, niveles, superficie por nivel (ha, sin el cauce), porcentaje de cada localidad del INE por nivel, umbrales de SIAGUA y método.
- `datos/lecturas.json`: lecturas diarias de SIAGUA (MADES); se actualiza cada 3 horas con `.github/workflows/lecturas.yml` y `scripts/actualizar_lecturas.py`.
- `cateura.html`: seguimiento del vertedero Cateura (Bañado Sur, Asunción): lectura de la regla de Asunción, cota del agua y margen hasta la berma (63,00 m) y el coronamiento del dique (65,00 m) del PGA; usa `datos/lecturas.json` y `datos/cateura_piletas.geojson` (piletas trazadas con Sentinel-2).
- `datos/departamentos.geojson`: departamentos (INE 2022), simplificados, para el recuadro de ubicación.

## Uso en ArcGIS Online (Dashboards)
1. Contenido → Nuevo elemento → subir cada `datos/<estacion>.geojson` y publicarlo como capa de entidades alojada (o unirlos en una sola capa con un campo `estacion`).
2. En el mapa web, filtro o expresión de visualización `lectura <= <nivel>`; simbología por valores únicos: `-1` cauce, resto por rangos de `lectura`.
3. En el dashboard: selector de categoría o de número para el nivel (acción de filtro sobre `lectura`), indicadores con la superficie (`estaciones.json`, campo `ha`), tabla de localidades y gráfico de serie con `lecturas.json` (o directamente con la serie de SIAGUA).

## Método y límites
Cota del agua = cero de la regla + lectura. Terreno FABDEM (10 m); bajo agua el terreno por debajo de esa cota y conectado con el río.
Ceros: cada estación indica el suyo y cómo se obtuvo (oficial de la tabla FIUNA/FONPLATA 2003 cuando coincide con las lecturas actuales, altimetría SWOT o línea de agua en Sentinel-2).
No es un estudio hidráulico: no considera caudal, remansos, defensas, bombeo ni lluvia local. Error estimado ±1 m en altura.

Fuentes: SIAGUA (MADES); FABDEM (Universidad de Bristol); SWOT (NASA/CNES); INE 2022; imagen de fondo Esri.
