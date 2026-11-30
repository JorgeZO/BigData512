"""Comprueba de forma independiente los CSV agregados exportados por Databricks."""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


def auditar(data):
    def leer(nombre):
        with (data / nombre).open(encoding="utf-8", newline="") as archivo:
            return list(csv.DictReader(archivo))

    mensual = leer("resumen_mensual.csv")
    dashboard = leer("dashboard_tableau.csv")
    territorial = leer("quejas_distrito_mensual.csv")
    anual = leer("quejas_distrito_anual.csv")
    hallazgos = json.loads((data / "hallazgos.json").read_text(encoding="utf-8"))
    meses = [f"2025-{m:02d}-01" for m in range(1, 13)]
    assert sorted(r["mes"] for r in mensual) == meses, "Cobertura mensual inválida"
    assert len(dashboard) == 120, "El dashboard requiere 120 filas"
    assert Counter(r["visualizacion"] for r in dashboard) == {
        "viajes_mensuales": 12, "quejas_mensuales": 12,
        "indices": 24, "quejas_distrito": 72,
    }, "Categorías de visualización incompletas"
    assert len({tuple(r.values()) for r in dashboard}) == 120, "Filas repetidas"
    enero = next(r for r in mensual if r["mes"] == meses[0])
    por_mes = {r["mes"]: r for r in mensual}
    for metrica in ("viajes", "quejas"):
        assert sum(int(r[metrica]) for r in mensual) == int(hallazgos[metrica + "_anuales"])
        for fila in mensual:
            assert int(fila[metrica]) > 0, "Mes sin actividad"
            esperado = 100 * int(fila[metrica]) / int(enero[metrica])
            assert math.isclose(float(fila["indice_" + metrica]), esperado, rel_tol=1e-9)
    distritos = {"BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND", "SIN DISTRITO"}
    assert len(territorial) == 72 and len(anual) == 6
    assert {(r["mes"], r["distrito"]) for r in territorial} == {(m, d) for m in meses for d in distritos}
    totales_mes, totales_distrito = defaultdict(int), defaultdict(int)
    for fila in territorial:
        totales_mes[fila["mes"]] += int(fila["quejas"])
        totales_distrito[fila["distrito"]] += int(fila["quejas"])
    for mes in meses:
        assert totales_mes[mes] == int(por_mes[mes]["quejas"])
    for fila in anual:
        assert int(fila["quejas"]) == totales_distrito[fila["distrito"]]
        esperado = 100 * int(fila["quejas"]) / hallazgos["quejas_anuales"]
        assert math.isclose(float(fila["participacion_pct"]), esperado, rel_tol=1e-9, abs_tol=1e-9)
    for fila in dashboard:
        mes, vista = fila["mes"], fila["visualizacion"]
        if vista == "viajes_mensuales":
            esperado = int(por_mes[mes]["viajes"])
        elif vista == "quejas_mensuales":
            esperado = int(por_mes[mes]["quejas"])
        elif vista == "indices":
            metrica = "viajes" if fila["serie"] == "Viajes de taxi" else "quejas"
            esperado = float(por_mes[mes]["indice_" + metrica])
        else:
            esperado = next(int(r["quejas"]) for r in territorial if r["mes"] == mes and r["distrito"] == fila["distrito"])
        assert math.isclose(float(fila["valor"]), esperado, rel_tol=1e-9, abs_tol=1e-9), fila
    return {"estado": "OK", "meses": 12, "filas_dashboard": 120,
            "viajes_anuales": hallazgos["viajes_anuales"], "quejas_anuales": hallazgos["quejas_anuales"]}


if __name__ == "__main__":
    print(json.dumps(auditar(Path(__file__).resolve().parents[1] / "data"), ensure_ascii=False, indent=2))
