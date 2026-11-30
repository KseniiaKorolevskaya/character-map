from fastapi.testclient import TestClient
import main

def test_api(monkeypatch):
    monkeypatch.setattr(main,'analyze',lambda text: {'characters':[],'graph':{'nodes':[],'edges':[]},'warnings':[]})
    c=TestClient(main.app)
    assert c.get('/').status_code==200
    assert c.get('/docs').status_code==200
    r=c.post('/api/analyze',json={'text':'Иван.'}); assert r.status_code==201
    url='/api/analyses/'+r.json()['analysis_id']
    for suffix in ('','/characters','/graph','/top'): assert c.get(url+suffix).status_code==200
    assert c.post('/api/analyze',json={'text':' '}).status_code==422
    assert c.get('/api/analyses/missing').status_code==404
