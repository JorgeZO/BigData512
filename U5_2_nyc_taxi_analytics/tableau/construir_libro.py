"""Construye las cuatro hojas de U5.2 desde los agregados de Databricks.

Reutiliza la estructura de conexión CSV nativa del libro del proyecto final.
No modifica ese libro. La única fuente del nuevo libro son agregados de U5.2.
"""
from pathlib import Path
from copy import deepcopy
import json
import uuid
import zipfile
import xml.etree.ElementTree as E
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
DATA=HERE.parent/'data/processed'
def sub(p,tag,text=None,**attrs):
    e=E.SubElement(p,tag,{k.replace('_','-'):str(v) for k,v in attrs.items()})
    if text is not None:e.text=str(text)
    return e

def main():
    daily=pd.read_csv(DATA/'demanda_diaria.csv')
    week=pd.read_csv(DATA/'demanda_semanal.csv')
    hour=pd.read_csv(DATA/'demanda_horaria.csv')
    zones=pd.read_csv(DATA/'demanda_por_zona.csv').sort_values(['total_viajes','id_zona'],ascending=[False,True]).head(10)
    records=[]
    for t in daily.itertuples():records.append(dict(fecha=t.fecha_viaje,vista='diaria',dia='',zona='',valor=t.total_viajes,unidad='Viajes/día',hora=''))
    for t in week.itertuples():records.append(dict(fecha='',vista='semanal',dia=f'{t.dia_semana} {t.nombre_dia}',zona='',valor=t.promedio_diario,unidad='Promedio de viajes/día',hora=''))
    for t in hour.itertuples():records.append(dict(fecha='',vista='horaria',dia=f'{t.dia_semana} {t.nombre_dia}',zona='',valor=t.promedio_por_dia,unidad='Promedio de viajes/día en esa hora',hora=f'{t.hora:02d}'))
    for rank,t in enumerate(zones.itertuples(),1):records.append(dict(fecha='',vista='zonas',dia='',zona=f'{rank:02d}. {t.zona}',valor=t.total_viajes,unidad='Viajes del trimestre',hora=''))
    frame=pd.DataFrame(records,columns=['fecha','vista','dia','zona','valor','unidad','hora'])
    assert len(frame)==275 and frame.valor.notna().all()
    frame.to_csv(DATA/'dashboard_tableau.csv',index=False)

    template=ROOT/'Proyecto_3er_Parcial_Taxi_2025/tableau/Taxi_Calle_2025.twbx'
    with zipfile.ZipFile(template) as archive:
        native_workbook=E.fromstring(archive.read('Taxi_Calle_2025.twb'))
        native=native_workbook.find('datasources/datasource')
    source=deepcopy(native)
    DS=source.get('name')
    source.set('caption','U5.2 · Agregados Databricks · enero-marzo 2025')
    mapping={'mes':'fecha','visualizacion':'vista','serie':'dia','distrito':'zona'}
    captions={'fecha':'Fecha de inicio','vista':'Vista','dia':'Día de la semana','zona':'Zona de origen',
              'valor':'Valor de la vista','unidad':'Unidad','hora':'Hora de Nueva York'}
    for el in source.iter():
        for k,v in list(el.attrib.items()):
            for old,new in mapping.items():
                v=v.replace('['+old+']','['+new+']')
                if v==old:v=new
            el.set(k,v)
        if el.text:
            for old,new in mapping.items():
                el.text=el.text.replace('['+old+']','['+new+']')
                if el.text==old:el.text=new
    fields=[('fecha','date','dimension','ordinal'),('vista','string','dimension','nominal'),
            ('dia','string','dimension','nominal'),('zona','string','dimension','nominal'),
            ('valor','real','measure','quantitative'),('unidad','string','dimension','nominal'),
            ('hora','string','dimension','ordinal')]
    for relation in source.findall('.//relation'):
        columns=relation.find('columns')
        if columns is not None:
            columns.clear();columns.attrib.update({'character-set':'UTF-8','header':'yes','locale':'en_US','separator':','})
            for i,(name,dtype,*_) in enumerate(fields):sub(columns,'column',datatype=dtype,name=name,ordinal=i)
    for conn in source.findall('connection/named-connections/named-connection/connection'):
        conn.set('directory','Data');conn.set('filename','dashboard_tableau.csv')
    metadata=source.find('connection/metadata-records')
    model=next(m for m in metadata.findall('metadata-record') if m.findtext('remote-name')=='unidad')
    new=deepcopy(model)
    for tag,text in [('remote-name','hora'),('local-name','[hora]'),('remote-alias','hora'),('ordinal','6')]:new.find(tag).text=text
    metadata.append(new)
    for c in list(source.findall('column')):
        if c.find('calculation') is not None:source.remove(c)
        elif c.get('name','').strip('[]') in captions:c.set('caption',captions[c.get('name').strip('[]')])
    layout=source.find('layout')
    c=E.Element('column',{'caption':captions['hora'],'datatype':'string','name':'[hora]','role':'dimension','type':'ordinal'})
    source.insert(list(source).index(layout),c)
    metrics={'ViajesDiarios':'Viajes/día','PromedioSemana':'Promedio de viajes/día',
             'PromedioHora':'Promedio de viajes/día en esa hora','ViajesZona':'Viajes del trimestre'}
    for name,caption in metrics.items():
        c=E.Element('column',{'caption':caption,'datatype':'real','name':f'[{name}]','role':'measure','type':'quantitative'})
        sub(c,'calculation',**{'class':'tableau','formula':'[valor]'})
        source.insert(list(source).index(layout),c)
    r=E.Element('workbook',{key:native_workbook.get(key) for key in ['original-version','version','source-build','locale']})
    manifest=deepcopy(native_workbook.find('document-format-change-manifest'))
    for item in list(manifest):
        if 'WorkbookFingerprinting' in item.tag:manifest.remove(item)
    r.append(manifest)
    sources=sub(r,'datasources');sources.append(source)
    def q(field):return f'[{DS}].[{field}]'
    def col(parent,name,dtype,role,type_,caption=None):
        c=sub(parent,'column',name=f'[{name}]',datatype=dtype,role=role,type=type_)
        if caption:c.set('caption',caption)
        return c
    def style(p,element,**attrs):
        rule=sub(p,'style-rule',element=element)
        for key,value in attrs.items():sub(rule,'format',attr=key.replace('_','-'),value=value)
        return rule
    worksheets=sub(r,'worksheets')
    sheets=[('1. Evolución diaria','diaria','ViajesDiarios','Evolución diaria · viajes válidos','Line','fecha'),
            ('2. Demanda semanal','semanal','PromedioSemana','Demanda media por día de la semana','Bar','dia'),
            ('3. Mapa de calor','horaria','PromedioHora','Promedio por día y hora · Nueva York','Square','hora'),
            ('4. Top 10 zonas','zonas','ViajesZona','Top 10 zonas de origen · trimestre','Bar','zona')]
    for name,key,metric,title,mark,dimension in sheets:
        ws=sub(worksheets,'worksheet',name=name)
        sub(sub(sub(ws,'layout-options'),'title'),'formatted-text')
        sub(ws.find('layout-options/title/formatted-text'),'run',title,fontname='Arial',fontsize='14',bold='true')
        table=sub(ws,'table');view=sub(table,'view')
        sub(sub(view,'datasources'),'datasource',caption=source.get('caption'),name=DS)
        dep=sub(view,'datasource-dependencies',datasource=DS)
        for n,dtype,role,ty in fields:col(dep,n,dtype,role,ty,captions[n])
        sub(col(dep,metric,'real','measure','quantitative',metrics[metric]),'calculation',**{'class':'tableau','formula':'[valor]'})
        for n,*_ in fields:
            kind='qk' if n in ['fecha','valor'] else 'nk'
            sub(dep,'column-instance',column=f'[{n}]',name=f'[none:{n}:{kind}]',type='quantitative' if kind=='qk' else 'nominal',pivot='key',derivation='None')
        sub(dep,'column-instance',column=f'[{metric}]',name=f'[sum:{metric}:qk]',type='quantitative',pivot='key',derivation='Sum')
        filt=sub(view,'filter',**{'class':'categorical','column':q('none:vista:nk')})
        sub(sub(filt,'groupfilter',function='union'),'groupfilter',function='member',level='[none:vista:nk]',member='"'+key+'"')
        sub(view,'aggregation',value='true')
        st=sub(table,'style');style(st,'axis',font_family='Arial',font_size='10')
        pane=sub(sub(table,'panes'),'pane',selection_relaxation_option='selection-relaxation-allow')
        sub(sub(pane,'view'),'breakdown',value='auto');sub(pane,'mark',**{'class':mark})
        if key=='horaria':sub(sub(pane,'encodings'),'color',column=q('sum:'+metric+':qk'))
        ps=sub(pane,'style');style(ps,'mark',color='#146c94' if key!='zonas' else '#dc7827',size='0.8',mark_labels_show='false')
        if key=='horaria':
            sub(table,'rows',q('none:dia:nk'));sub(table,'cols',q('none:hora:nk'))
        elif key=='zonas':
            sub(table,'rows',q('none:zona:nk'));sub(table,'cols',q('sum:'+metric+':qk'))
        else:
            sub(table,'rows',q('sum:'+metric+':qk'));sub(table,'cols',q('none:'+dimension+(':qk' if dimension=='fecha' else ':nk')))
        sub(ws,'simple-id',uuid='{'+str(uuid.uuid4()).upper()+'}')
    DASH='U5.2 NYC Taxi Analytics · JorgeZO'
    dash=sub(sub(r,'dashboards'),'dashboard',name=DASH)
    sub(dash,'style');sub(dash,'size',minwidth=1440,maxwidth=1440,minheight=1200,maxheight=1200)
    zs=sub(dash,'zones',is_pixels='true')
    def textzone(i,text,x,y,w,h,size):
        z=sub(zs,'zone',id=i,x=x,y=y,w=w,h=h,type_v2='text')
        sub(sub(z,'formatted-text'),'run',text,fontname='Arial',fontsize=size,fontcolor='#163e55')
    textzone(1,'NYC Taxi Analytics · primer trimestre de 2025',24,14,1380,52,27)
    textzone(2,'Jorge Adalberto Zuñiga Oliva · Matrícula 82005 · Grupo 512',26,74,1370,32,16)
    textzone(3,'Taxis amarillos · viajes con inicio en enero-marzo, distancia y duración positivas',26,112,1370,30,13)
    for i,name,x,y,w,h in [(4,sheets[0][0],25,158,1390,300),(5,sheets[1][0],25,485,665,285),
                         (6,sheets[2][0],25,795,1390,270),(7,sheets[3][0],715,485,700,285)]:
        sub(zs,'zone',id=i,x=x,y=y,w=w,h=h,name=name,show_title='true')
    sub(zs,'zone',id=10,x=1030,y=1072,w=380,h=60,type_v2='color',name=sheets[2][0],param=q('sum:PromedioHora:qk'))
    textzone(8,'Fuente: NYC TLC. Agregados calculados con PySpark y Spark SQL en Databricks.',26,1142,1370,24,12)
    textzone(9,'Semana y mapa de calor: promedio por ocurrencia (12 martes y 13 de cada otro día). Ranking fijo del trimestre.',26,1170,1370,24,11)
    sub(dash,'simple-id',uuid='{'+str(uuid.uuid4()).upper()+'}')
    w=sub(sub(r,'windows'),'window',**{'class':'dashboard','name':DASH,'maximized':'true'})
    v=sub(w,'viewpoints')
    for name,*_ in sheets:sub(sub(v,'viewpoint',name=name),'zoom',type='entire-view')
    sub(w,'active',id='4')
    exp=sub(r,'explain-data',enabled_for_viewer='false',extreme_values_enabled_for_all='false')
    sub(sub(exp,'explanation-types'),'explanation-type',type='number-of-records',enabled='false')
    E.indent(r,space='  ')
    xml=E.tostring(r,encoding='utf-8',xml_declaration=True)
    target=HERE/'U5_2_NYC_Taxi_JorgeZO.twbx'
    target.with_suffix('.twb').write_bytes(xml)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('U5_2_NYC_Taxi_JorgeZO.twb',xml)
        archive.writestr('Data/dashboard_tableau.csv',(DATA/'dashboard_tableau.csv').read_bytes())
    assert len(r.findall('worksheets/worksheet'))==4 and len(r.findall('dashboards/dashboard'))==1
    print(json.dumps({'libro':str(target),'hojas':4,'dashboard':1,'filas_agregadas':len(frame),'fuentes':1},ensure_ascii=False))

if __name__=='__main__':main()
