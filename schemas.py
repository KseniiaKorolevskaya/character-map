from pydantic import BaseModel, Field
class Request(BaseModel):
    text:str=Field(min_length=1,max_length=30000)
class Mention(BaseModel):
    text:str
    start:int
    end:int
class Character(BaseModel):
    canonical_name:str
    mentions:list[Mention]
    count:int
class Node(BaseModel):
    id:str
    count:int
class Edge(BaseModel):
    source:str
    target:str
    weight:int
class Graph(BaseModel):
    nodes:list[Node]
    edges:list[Edge]
class Result(BaseModel):
    analysis_id:str
    characters:list[Character]
    graph:Graph
    warnings:list[str]
