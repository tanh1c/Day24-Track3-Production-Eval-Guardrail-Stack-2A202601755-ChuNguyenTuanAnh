from __future__ import annotations
from dataclasses import dataclass
from config import RERANK_TOP_K
_MODEL_CACHE={}
@dataclass
class RerankResult:
    text:str; original_score:float; rerank_score:float; metadata:dict; rank:int
class CrossEncoderReranker:
    def __init__(self,model_name='BAAI/bge-reranker-v2-m3'): self.model_name=model_name; self._model=None
    def _load_model(self):
        if self._model is None:
            if self.model_name not in _MODEL_CACHE:
                from sentence_transformers import CrossEncoder
                _MODEL_CACHE[self.model_name]=CrossEncoder(self.model_name)
            self._model=_MODEL_CACHE[self.model_name]
        return self._model
    def rerank(self,query,documents,top_k=RERANK_TOP_K):
        if not documents or top_k<=0:return []
        scores=list(self._load_model().predict([(query,d['text']) for d in documents]))
        scored=sorted(zip(scores,documents,strict=True),key=lambda x:float(x[0]),reverse=True)[:top_k]
        return [RerankResult(d['text'],float(d.get('score',0)),float(s),dict(d.get('metadata',{})),i) for i,(s,d) in enumerate(scored,1)]
