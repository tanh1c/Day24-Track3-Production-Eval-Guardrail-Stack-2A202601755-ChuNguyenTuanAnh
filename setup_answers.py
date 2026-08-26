from __future__ import annotations
"""Generate answers_50q.json with the restored Day 18 production RAG pipeline."""
import json,os,sys,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
def check_day18_files():
    required=['src/m1_chunking.py','src/m2_search.py','src/m3_rerank.py','src/m4_eval.py','src/m5_enrichment.py','src/pipeline.py']
    missing=[p for p in required if not os.path.exists(p)]
    if missing: print('Missing Day 18 files:',*missing,sep='\n  '); return False
    return True
def main():
    if not check_day18_files(): raise SystemExit(1)
    from src.pipeline import build_pipeline,run_query
    with open('test_set_50q.json',encoding='utf-8') as f:test_set=json.load(f)
    if len(test_set)!=50:raise ValueError(f'Expected 50 questions, got {len(test_set)}')
    search,reranker=build_pipeline(); answers=[];start=time.time()
    for i,item in enumerate(test_set,1):
        answer,contexts=run_query(item['question'],search,reranker)
        answers.append({'id':item['id'],'distribution':item['distribution'],'question':item['question'],'answer':answer,'contexts':contexts,'ground_truth':item['ground_truth']})
        if i%10==0:print(f'[{i}/50] {time.time()-start:.1f}s')
    with open('answers_50q.json','w',encoding='utf-8') as f:json.dump(answers,f,ensure_ascii=False,indent=2)
    print('Saved answers_50q.json')
if __name__=='__main__':main()
