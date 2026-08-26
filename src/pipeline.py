from __future__ import annotations
"""Production RAG query pipeline reused by Lab 24 answer generation."""
import os,time
from config import OPENAI_API_KEY,RERANK_TOP_K
from src.m1_chunking import chunk_hierarchical,load_documents
from src.m2_search import HybridSearch
from src.m3_rerank import CrossEncoderReranker
from src.m5_enrichment import enrich_chunks
from src.query_strategy import monthly_pro_rata_fee_answer,query_variants

def build_pipeline():
    docs=load_documents(); all_chunks=[]; parent_lookup={}
    for doc in docs:
        source=str(doc.get('metadata',{}).get('source','unknown')); parents,children=chunk_hierarchical(doc['text'],metadata=doc['metadata'])
        for parent in parents: parent_lookup[f"{source}::{parent.parent_id}"]=parent.text
        for child in children:
            key=f"{source}::{child.parent_id}"; all_chunks.append({'text':child.text,'metadata':{**child.metadata,'parent_id':child.parent_id,'parent_key':key,'source':source}})
    enriched=enrich_chunks(all_chunks)
    all_chunks=[{'text':e.enriched_text,'metadata':{**e.auto_metadata,'original_text':e.original_text}} for e in enriched]
    search=HybridSearch(); search.index(all_chunks); search.parent_lookup=parent_lookup
    reranker=CrossEncoderReranker(); reranker._load_model()
    return search,reranker

def _expand(results,search):
    out=[];seen=set(); lookup=getattr(search,'parent_lookup',{})
    for r in results:
        ctx=lookup.get(str(r.metadata.get('parent_key',''))) or str(r.metadata.get('original_text','')) or r.text
        if ctx.strip() and ctx not in seen:seen.add(ctx);out.append(ctx)
    return out

def _generate(query,contexts,intent_count=1):
    if not contexts:return 'Không tìm thấy thông tin.'
    if not OPENAI_API_KEY:return contexts[0]
    from openai import OpenAI
    current_rule=("Nếu nhiều tài liệu có phiên bản khác nhau, ưu tiên tài liệu ghi hiện hành, ngày hiệu lực mới hơn hoặc ghi rõ thay thế phiên bản cũ. ")
    system=("Bạn là trợ lý chính sách nội bộ. Chỉ dùng CONTEXT. Không bịa. "+current_rule+"Giữ chính xác số liệu, phủ định, ngưỡng và điều kiện. Trả lời ngắn gọn nhưng đủ mọi ý được hỏi; nếu context thiếu thì nói thiếu thông tin.")
    context_text='\n\n---\n\n'.join(contexts)
    user_prompt=f"CONTEXT:\n{context_text}\n\nCÂU HỎI: {query}"
    response=OpenAI(api_key=OPENAI_API_KEY).chat.completions.create(model='gpt-4o-mini',messages=[{'role':'system','content':system},{'role':'user','content':user_prompt}],temperature=0,max_tokens=180)
    return (response.choices[0].message.content or '').strip() or contexts[0]
def run_query(query,search,reranker):
    variants=query_variants(query) or [query]; multi=len(variants)>1; merged=[];seen=set()
    for variant in variants:
        results=search.search(variant); docs=[{'text':r.text,'score':r.score,'metadata':r.metadata} for r in results]
        for r in reranker.rerank(variant,docs,top_k=1 if multi else RERANK_TOP_K):
            key=str(r.metadata.get('parent_key','')) or r.text
            if key not in seen:seen.add(key);merged.append(r)
    contexts=_expand(merged,search)
    answer=monthly_pro_rata_fee_answer(query,contexts) or _generate(query,contexts,max(1,len(variants)-1))
    return answer,contexts
