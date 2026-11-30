from pathlib import Path
from uuid import uuid4
from threading import Lock
from collections import OrderedDict
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from schemas import Request, Result, Character, Graph
from analyzer import analyze
from typing import Literal
app=FastAPI(title='Карта персонажей',version='1.0.0')
base=Path(__file__).resolve().parent
app.mount('/static',StaticFiles(directory=base/'static'),name='static')
store=OrderedDict()
lock=Lock()
@app.get('/',include_in_schema=False)
def home(): return FileResponse(base/'static/index.html')
@app.get('/api/health')
def health(): return {'status':'ok'}
@app.post('/api/analyze',response_model=Result,status_code=201)
def create(body:Request):
    if not body.text.strip(): raise HTTPException(422,'Введите непустой текст')
    result=Result(analysis_id=str(uuid4()),**analyze(body.text))
    with lock:
        store[result.analysis_id]=result
        if len(store)>100: store.popitem(last=False)
    return result
@app.get('/api/analyses/{id}',response_model=Result)
def get(id:str):
    with lock: result=store.get(id)
    if result is None: raise HTTPException(404,'Анализ не найден')
    return result
@app.get('/api/analyses/{id}/characters',response_model=list[Character])
def characters(id:str,min_count:int=Query(1,ge=1),sort:Literal['count','name']='count'):
    rows=[c for c in get(id).characters if c.count>=min_count]
    return sorted(rows,key=lambda c:c.canonical_name if sort=='name' else (-c.count,c.canonical_name))
@app.get('/api/analyses/{id}/graph',response_model=Graph)
def graph(id:str): return get(id).graph
@app.get('/api/analyses/{id}/top',response_model=list[Character])
def top(id:str,limit:int=Query(5,ge=1,le=100)): return get(id).characters[:limit]
