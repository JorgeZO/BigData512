#!/usr/bin/env python3
"""Descarga originales públicos de 2025. No limpia, transforma ni agrega registros.
Uso: python3 descargar_fuentes.py --dest ./ingesta --workers 4
Requiere Python 3.9+ y curl. Genera ingesta_2025.zip para un volumen de Databricks.
"""
import argparse, concurrent.futures, hashlib, json, subprocess, time, urllib.parse, zipfile
from datetime import datetime, timezone
from pathlib import Path

API='https://data.cityofnewyork.us/resource/erm2-nwe9.json'
WHERE="created_date >= '2025-01-01T00:00:00' AND created_date < '2026-01-01T00:00:00' AND complaint_type = 'Street Condition'"
FIELDS='unique_key,created_date,closed_date,complaint_type,descriptor,borough,community_board,status,latitude,longitude'

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def curl_file(url,path,resume=False):
    path=Path(path); partial=Path(str(path)+'.part')
    last=None
    for attempt in range(5):
        args=['curl','--fail','--location','--silent','--show-error','--connect-timeout','30','--max-time','1200']
        if resume and partial.exists(): args+=['--continue-at','-']
        args += [url,'--output',str(partial)]
        result=subprocess.run(args)
        if result.returncode==0:
            partial.replace(path); return
        last=result.returncode; time.sleep(min(2**attempt,15))
    raise RuntimeError(f'Descarga incompleta ({last}): {url}. Se conservó {partial} para reanudar.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest',default='ingesta_taxi_2025')
    parser.add_argument('--workers',default=4,type=int)
    parser.add_argument('--chunk-mb',default=4,type=int,help='Tamaño de fragmentos para cargas web que rechazan archivos grandes.')
    args=parser.parse_args(); root=Path(args.dest).resolve()
    (root/'taxi').mkdir(parents=True,exist_ok=True); (root/'311').mkdir(exist_ok=True)
    def taxi(month):
        name=f'yellow_tripdata_2025-{month:02d}.parquet'; path=root/'taxi'/name
        url='https://d37ci6vzurychx.cloudfront.net/trip-data/'+name
        if not path.exists(): curl_file(url,path,resume=True)
        with path.open('rb') as f:
            assert f.read(4)==b'PAR1'; f.seek(-4,2); assert f.read()==b'PAR1'
        print('TLC',name,path.stat().st_size,flush=True)
        return {'fuente':'TLC','url':url,'archivo':'taxi/'+name,'bytes':path.stat().st_size,'sha256':digest(path)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(args.workers,12))) as pool:
        manifest=list(pool.map(taxi,range(1,13)))
    def api_url(params): return API+'?'+urllib.parse.urlencode(params)
    count_path=root/'311'/'count.json'
    curl_file(api_url({'$select':'count(*) as total','$where':WHERE}),count_path)
    expected=int(json.loads(count_path.read_text())[0]['total']); assert expected>0
    # El límite explícito debe superar el total y se valida antes de aceptar la descarga.
    limit=max(expected+10000,200000)
    detail=root/'311'/'records.json'
    detail_url=api_url({'$select':FIELDS,'$where':WHERE,'$limit':limit})
    curl_file(detail_url,detail)
    rows=json.loads(detail.read_text()); assert len(rows)==expected,(len(rows),expected)
    assert len({r['unique_key'] for r in rows})==expected,'Identificadores repetidos en la descarga.'
    page=root/'311'/'page_0001.jsonl'
    with page.open('w',encoding='utf-8') as f:
        for row in rows: f.write(json.dumps(row,ensure_ascii=False)+'\n')
    snapshot={'registros':len(rows),'filtro':WHERE,'descarga_utc':datetime.now(timezone.utc).isoformat(),'url':detail_url}
    (root/'311'/'snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest.append({'fuente':'311','url':detail_url,'archivo':'311/page_0001.jsonl','bytes':page.stat().st_size,'sha256':digest(page)})
    (root/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    package=root.parent/'ingesta_2025.zip'
    with zipfile.ZipFile(package,'w',zipfile.ZIP_STORED) as z:
        for item in manifest: z.write(root/item['archivo'],item['archivo'])
        for rel in ['manifest.json','311/snapshot.json']: z.write(root/rel,rel)
    chunks_root=root.parent/'ingesta_chunks'
    chunks_root.mkdir(parents=True,exist_ok=True)
    index=[]
    block_size=max(1,min(args.chunk_mb,16))*1024*1024
    for item in manifest:
        folder=chunks_root/item['archivo'];folder.mkdir(parents=True,exist_ok=True)
        parts=[]
        with (root/item['archivo']).open('rb') as file:
            number=0
            while True:
                content=file.read(block_size)
                if not content:break
                target=folder/f'{number:04d}.bin';target.write_bytes(content)
                parts.append(str(target.relative_to(chunks_root)));number+=1
        index.append({**item,'chunks':parts})
    (chunks_root/'index.json').write_text(json.dumps({'archivos':index,'snapshot_311':snapshot},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Registros 311:',len(rows)); print('Paquete para Databricks:',package)
    print('Alternativa para carga web: subir la carpeta',chunks_root,'al volumen. El notebook reconstruye y verifica los originales.')

if __name__=='__main__': main()
