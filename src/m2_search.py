from __future__ import annotations

"""Day 18 lineage: Vietnamese BM25 + BGE-M3 dense retrieval + RRF."""

from dataclasses import dataclass

from config import BM25_TOP_K, COLLECTION_NAME, DENSE_TOP_K, EMBEDDING_DIM, EMBEDDING_MODEL, HYBRID_TOP_K, QDRANT_HOST, QDRANT_PORT


@dataclass
class SearchResult:
    text: str
    score: float
    metadata: dict
    method: str


def segment_vietnamese(text: str) -> str:
    try:
        from underthesea import word_tokenize
        return word_tokenize(text, format="text").replace("_", " ")
    except Exception:
        return text


class BM25Search:
    def __init__(self):
        self.documents = []
        self.bm25 = None
    def index(self, chunks: list[dict]) -> None:
        from rank_bm25 import BM25Okapi
        self.documents = list(chunks)
        tokens = [segment_vietnamese(chunk["text"]).lower().split() for chunk in chunks]
        self.bm25 = BM25Okapi(tokens) if tokens else None
    def search(self, query: str, top_k: int = BM25_TOP_K) -> list[SearchResult]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(segment_vietnamese(query).lower().split())
        indices = sorted(range(len(scores)), key=lambda i: float(scores[i]), reverse=True)[:top_k]
        return [SearchResult(self.documents[i]["text"], float(scores[i]), dict(self.documents[i].get("metadata", {})), "bm25") for i in indices if float(scores[i]) > 0]


class DenseSearch:
    def __init__(self):
        from qdrant_client import QdrantClient
        self.client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)
        self.encoder = None
    def _encoder(self):
        if self.encoder is None:
            from sentence_transformers import SentenceTransformer
            self.encoder = SentenceTransformer(EMBEDDING_MODEL)
        return self.encoder
    def index(self, chunks: list[dict], collection: str = COLLECTION_NAME) -> None:
        from qdrant_client.models import Distance, PointStruct, VectorParams
        self.client.recreate_collection(collection_name=collection, vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE))
        if not chunks:
            return
        vectors = self._encoder().encode([chunk["text"] for chunk in chunks], normalize_embeddings=True, show_progress_bar=False)
        points = [PointStruct(id=i, vector=vector.tolist(), payload={**chunk.get("metadata", {}), "text": chunk["text"]}) for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))]
        self.client.upsert(collection_name=collection, points=points, wait=True)
    def search(self, query: str, top_k: int = DENSE_TOP_K, collection: str = COLLECTION_NAME) -> list[SearchResult]:
        vector = self._encoder().encode(query, normalize_embeddings=True).tolist()
        response = self.client.query_points(collection_name=collection, query=vector, limit=top_k, with_payload=True)
        output=[]
        for point in response.points:
            payload=dict(point.payload or {}); text=str(payload.pop("text", ""))
            if text: output.append(SearchResult(text, float(point.score), payload, "dense"))
        return output


def reciprocal_rank_fusion(results_list: list[list[SearchResult]], k: int = 60, top_k: int = HYBRID_TOP_K) -> list[SearchResult]:
    fused: dict[str, dict] = {}
    for results in results_list:
        for rank, result in enumerate(results):
            entry=fused.setdefault(result.text, {"score":0.0,"result":result,"rank":rank})
            entry["score"] += 1/(k+rank+1); entry["rank"]=min(entry["rank"],rank)
    ordered=sorted(fused.values(), key=lambda e:(-e["score"],e["rank"]))[:top_k]
    return [SearchResult(e["result"].text,float(e["score"]),dict(e["result"].metadata),"hybrid") for e in ordered]


class HybridSearch:
    def __init__(self): self.bm25=BM25Search(); self.dense=DenseSearch()
    def index(self,chunks): self.bm25.index(chunks); self.dense.index(chunks)
    def search(self,query,top_k=HYBRID_TOP_K): return reciprocal_rank_fusion([self.bm25.search(query),self.dense.search(query)],top_k=top_k)
