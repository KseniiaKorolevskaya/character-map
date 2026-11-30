from merging import merge
from graph import build_graph

def rec(name,start): return dict(name=name,text=name,start=start,end=start+len(name))
def test_merge():
    rows=merge([rec('Родион Раскольников',0),rec('Раскольников',25),rec('Родя',40)])
    assert len(rows)==1 and rows[0]['count']==3

def test_ambiguity():
    assert len(merge([rec('Иван Петров',0),rec('Иван Сидоров',20),rec('Иван',40)]))==3

def test_graph():
    rows=merge([rec('Иван',0),rec('Иван',5),rec('Пётр',10),rec('Иван',20),rec('Пётр',25)])
    assert build_graph(rows,[(0,15),(20,30)])['edges']==[dict(source='Иван',target='Пётр',weight=2)]
