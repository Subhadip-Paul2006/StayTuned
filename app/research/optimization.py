"""Explainable opt-in research decisions. No learned user state or AI router."""
from __future__ import annotations
from collections import OrderedDict
from app.runtime.metrics import record


class SourceObservations:
    def __init__(self):
        self.rows = OrderedDict()

    def observe(self, key, *, success, useful, evidence, duration):
        old = self.rows.get(key, {'runs':0,'success':0.,'useful':0.,'evidence':0.,'seconds':0.})
        runs = min(1000,old['runs']+1)
        row = {'runs':runs}
        for name,value in [('success',success),('useful',useful),('evidence',evidence),('seconds',duration)]:
            row[name] = old[name]+(float(value)-old[name])/runs
        self.rows[key] = row
        while len(self.rows)>64:
            self.rows.popitem(last=False)

    def rank(self, sources, category, browser_available):
        def score(source):
            history = self.rows.get((source.id,category),{})
            enough = history.get('runs',0)>=5
            rendered = source.access_method in {'PLAYWRIGHT_PUBLIC','JAVASCRIPT_RENDERED'} or source.parser_type=='javascript_rendered'
            unavailable = rendered and not browser_available
            return (unavailable, source.priority, source.health_status!='healthy',
                    -history.get('useful',0) if enough else 0,
                    -history.get('evidence',0) if enough else 0,
                    -history.get('success',0) if enough else 0,
                    history.get('seconds',0) if enough else 0, source.id)
        record('optimization.routing')
        return sorted(sources,key=score)


def compact_input(text, candidates, limit):
    """Select literal title-bearing windows; validators retain the full receipt.

    Separators are prompt structure, never treated as a source quotation. A claim
    excerpt spanning a separator cannot pass the existing full-document boundary.
    """
    pieces=[]
    remaining=max(0,min(int(limit),6000))
    for candidate in candidates[:5]:
        title=candidate.get('title','')
        position=text.casefold().find(title.casefold()) if title else -1
        if position<0 or remaining<=0:
            continue
        fragment=text[max(0,position-80):position+len(title)+900]
        separator = 2 if pieces else 0
        fragment=fragment[:max(0,remaining-separator)]
        if fragment and fragment not in pieces:
            pieces.append(fragment)
            remaining-=len(fragment)+separator
    value='\n\n'.join(pieces)
    record('optimization.input_characters',len(value))
    return value
