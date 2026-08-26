from __future__ import annotations
"""Day 18 lineage: deterministic pre-embedding context enrichment."""
from dataclasses import dataclass
@dataclass
class EnrichedChunk:
    original_text:str; enriched_text:str; summary:str; hypothesis_questions:list[str]; auto_metadata:dict; method:str

def enrich_chunks(chunks,methods=None):
    output=[]
    for chunk in chunks:
        text=str(chunk['text']); meta=dict(chunk.get('metadata',{})); source=str(meta.get('source','policy document'))
        first=next((line.strip('# ').strip() for line in text.splitlines() if line.strip()), text[:160])
        context=f"Nguồn: {source}. Chủ đề: {first[:160]}."
        output.append(EnrichedChunk(text,f"{context}\n\n{text}",first[:240],[],meta,'deterministic-context'))
    return output
