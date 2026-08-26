import json,os,sys
from pathlib import Path
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def test_blueprint_renderer_uses_measured_reports(tmp_path,monkeypatch):
    import scripts.render_blueprint as rb
    reports=tmp_path/'reports'; reports.mkdir()
    (reports/'ragas_50q.json').write_text(json.dumps({'per_distribution':{'factual':{'count':20,'avg_score':.8},'multi_hop':{'count':20,'avg_score':.6},'adversarial':{'count':10,'avg_score':.4}},'failure_clusters':{'dominant_failure_metric':'context_recall','dominant_failure_distribution':'adversarial'},'bonus':{'adversarial_avg_below_factual':True}}))
    (reports/'judge_results.json').write_text(json.dumps({'cohen_kappa':.7,'bonus_kappa_above_0_6':True}))
    (reports/'guard_results.json').write_text(json.dumps({'passed':20,'total':20,'pass_rate':1.0,'bonus_18_of_20':True,'latency':{'presidio_ms':{'p50':1,'p95':2,'p99':3},'nemo_ms':{'p50':10,'p95':20,'p99':30},'total_ms':{'p50':11,'p95':22,'p99':33},'latency_budget_ok':True,'budget_ms':500}}))
    monkeypatch.setattr(rb,'ROOT',tmp_path); rb.render(); text=(reports/'blueprint.md').read_text(); assert '0.6400' in text and '20/20' in text and "0.7000" in text
