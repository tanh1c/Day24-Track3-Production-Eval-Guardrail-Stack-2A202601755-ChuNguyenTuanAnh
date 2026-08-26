from __future__ import annotations
import re
_QUESTION_CUES=('bao nhiêu','nào','ai','gì','không','mấy','thế nào','như thế nào','bao lâu')
def _has_question_cue(text): return any(cue in text.lower() for cue in _QUESTION_CUES)
def _clean_fragment(text):
    frag=re.sub(r'\s+',' ',text).strip(' .?'); return f'{frag}?' if frag else ''
def query_variants(query):
    original=re.sub(r'\s+',' ',query).strip()
    if not original:return []
    parts=[_clean_fragment(p) for p in re.split(r'\?\s*',original) if _clean_fragment(p)]
    focused=[]
    if len(parts)>1 and all(_has_question_cue(p) for p in parts): focused=parts
    else:
        pair=re.split(r'\s+và\s+',original,maxsplit=1,flags=re.I)
        if len(pair)==2 and all(_has_question_cue(p) for p in pair): focused=[_clean_fragment(p) for p in pair]
    return list(dict.fromkeys([original]+[p for p in focused if p]))
def _parse_amount_vnd(query):
    m=re.search(r'(\d+(?:[.,]\d+)?)\s*(triệu|tr\b|million|tỷ|billion)?',query.lower())
    if not m:return None
    v=float(m.group(1).replace(',','.')); unit=(m.group(2) or '').strip()
    if unit in {'triệu','tr','million'}:v*=1_000_000
    elif unit in {'tỷ','billion'}:v*=1_000_000_000
    return v
def _fmt(v):return f'{int(round(v)):,}'.replace(',','.')
def monthly_pro_rata_fee_answer(query,contexts):
    joined=re.sub(r'[*_`#>]','', '\n'.join(contexts)); q=query.lower(); c=joined.lower()
    if 'tạm ứng' not in q or 'tạm ứng' not in c:return None
    amount=_parse_amount_vnd(query); elapsed=re.search(r'(?:sau\s+)?(\d+)\s*ngày',q); grace=re.search(r'trong vòng\s+(\d+)\s*ngày',c); rate=re.search(r'(\d+(?:[.,]\d+)?)\s*%\s*/?\s*tháng',c)
    if not(amount and elapsed and grace and rate):return None
    overdue=max(0,int(elapsed.group(1))-int(grace.group(1)))
    if overdue==0:return 'Khoản tạm ứng chưa quá hạn nên phí phạt là 0 VNĐ.'
    monthly=float(rate.group(1).replace(',','.'))/100; fee=amount*monthly*overdue/30
    return f'Khoản tạm ứng quá hạn {overdue} ngày; phí phạt pro-rata là {_fmt(fee)} VNĐ ({_fmt(amount)} × {monthly*100:g}% × {overdue}/30).'
