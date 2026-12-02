"""Verifica notebooks ejecutados, correlaciones, reconciliaciones y libro Tableau de la ampliación."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import ast
import json
import zipfile
import xml.etree.ElementTree as E
import nbformat
import numpy as np
import pandas as pd

RAIZ=Path(__file__).resolve().parents[1]
def main():
    paths=['U3_1_modelos_ml/notebooks/U3_3_series_red_neuronal.ipynb',
           'U3_1_modelos_ml/notebooks/U4_4_correlacion_Pearson.ipynb',
           'U5_2_nyc_taxi_analytics/notebooks/U5_2_NYC_Taxi_Analytics_Practica_Integradora.ipynb']
    records=[]
    for name in paths:
        p=RAIZ/name;nb=nbformat.read(p,as_version=4);nbformat.validate(nb)
        cells=[c for c in nb.cells if c.cell_type=='code' and c.source.strip()]
        assert 'Jorge Adalberto Zuñiga Oliva' in nb.cells[0].source,name
        for cell in cells:
            ast.parse(cell.source)
            assert cell.execution_count is not None,name
            assert not any(o.output_type=='error' for o in cell.outputs),name
            assert not any(o.output_type=='stream' and 'ConvergenceWarning' in o.text for o in cell.outputs),name
        records.append({'notebook':name,'celdas_ejecutadas':len(cells),'errores':0,'sha256':sha256(p.read_bytes()).hexdigest()})
    u3=RAIZ/'U3_1_modelos_ml/data/processed'
    corr=pd.read_csv(u3/'U4_4_pearson_21_pares.csv')
    assert len(corr)==21 and not corr.duplicated(['variable_x','variable_y']).any()
    assert corr.pearson.between(-1,1).all()
    assert np.allclose(corr.intensidad,corr.pearson.abs())
    u5=RAIZ/'U5_2_nyc_taxi_analytics'
    evidence=json.loads((u5/'evidencia/ejecucion_databricks.json').read_text())
    audit=json.loads((u5/'evidencia/auditoria_independiente.json').read_text())
    for key in ['originales','validos_movilidad','rechazados_movilidad','validos_tarifas_positivas','dias']:
        assert evidence[key]==audit[key],key
    assert evidence['originales']==evidence['validos_movilidad']+evidence['rechazados_movilidad']
    for name,n in [('demanda_diaria',90),('demanda_horaria',168),('demanda_por_zona',None)]:
        df=pd.read_csv(u5/f'data/processed/{name}.csv')
        if n:assert len(df)==n,name
        assert int(df.total_viajes.sum())==evidence['validos_movilidad'],name
    weekly=pd.read_csv(u5/'data/processed/demanda_semanal.csv')
    assert weekly.numero_dias.sum()==90
    assert np.allclose(weekly.promedio_diario,weekly.total_viajes/weekly.numero_dias)
    assert all(evidence['comprobaciones'].values())
    with zipfile.ZipFile(u5/'tableau/U5_2_NYC_Taxi_JorgeZO.twbx') as archive:
        name=next(n for n in archive.namelist() if n.endswith('.twb'))
        tree=E.fromstring(archive.read(name))
        conn=tree.find('datasources/datasource/connection/named-connections/named-connection/connection')
        csv=archive.read(conn.get('directory')+'/'+conn.get('filename'))
        assert csv==(u5/'data/processed/dashboard_tableau.csv').read_bytes()
        assert len(tree.findall('worksheets/worksheet'))==4
        assert len(tree.findall('dashboards/dashboard'))==1
        assert len(tree.findall('windows/window/viewpoints/viewpoint/zoom'))==4
    result={'verificado_utc':datetime.now(timezone.utc).isoformat(),'resultado':'correcto',
            'notebooks':records,'pearson_parejas':21,'csv_tableau_identico':True,
            'tableau_hojas':4,'tableau_dashboard':1,'contraste_independiente':'coincide'}
    (RAIZ/'reportes/verificacion_nuevas_practicas.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
