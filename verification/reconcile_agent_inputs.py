"""Independent audit of the configured review/listing files; no app/data writes."""
from pathlib import Path
from collections import Counter
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
def read(relative):
    return [json.loads(line) for line in (ROOT/relative).read_text().splitlines() if line.strip()]
def duplicates(rows, ignore=()):
    keys=[json.dumps({k:v for k,v in row.items() if k not in ignore},sort_keys=True) for row in rows]
    return len(keys)-len(set(keys))
def run():
    raw_path='dataset/Appliances_10000.jsonl';clean_path='output/Appliances_cleaned_10000.jsonl'
    raw=read(raw_path);clean=read(clean_path);base=read('dataset/Appliances_sample.jsonl');qa=read('output/Appliances_10000_50_examples.jsonl');meta=read('output/Appliances_metadata_10000.jsonl')
    prov=json.loads((ROOT/'dataset/Appliances_10000.provenance.json').read_text())
    parents=Counter(r['parent_asin'] for r in raw);meta_parents=Counter(r['parent_asin'] for r in meta)
    refs=[r['original_row_number'] for r in clean]
    def populated(v):
        if isinstance(v,dict):return any(populated(x) for x in v.values())
        if isinstance(v,list):return any(populated(x) for x in v)
        return v is not None and bool(str(v).strip())
    result={
        'raw_rows':len(raw),'cleaned_rows':len(clean),'original_rows':len(base),'qa_rows':len(qa),
        'raw_exact_duplicates':duplicates(raw),'cleaned_exact_duplicates':duplicates(clean,('original_row_number',)),
        'original_prefix_preserved':raw[:len(base)]==base,'cleaned_source_references_unique_complete':len(set(refs))==len(raw) and set(refs)==set(range(1,len(raw)+1)),
        'reviewed_parent_asins':len(parents),'metadata_rows':len(meta),'duplicate_metadata_keys':sum(c-1 for c in meta_parents.values() if c>1),
        'matched_parent_asins':len(parents.keys() & meta_parents.keys()),'unmatched_parent_asins':len(parents.keys()-meta_parents.keys()),
        'left_join_review_rows':sum(count*max(1,meta_parents[parent]) for parent,count in parents.items()),
        'low_rated_rows':sum(r['rating']<=2 for r in raw),'verified_purchase_rows':sum(bool(r['verified_purchase']) for r in raw),
        'metadata_without_any_listing_text':sum(not any(populated(r.get(f)) for f in ('features','description','details')) for r in meta),
        'source_marker_occurrences':{p:(ROOT/p).read_text().count('unsafe_allow_html') for p in (raw_path,clean_path,'output/Appliances_metadata_10000.jsonl')},
        'checksums_match':{key:hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==prov[key] for key,path in [('base_sha256','dataset/Appliances_sample.jsonl'),('raw_sha256',raw_path),('cleaned_sha256',clean_path)]},
        'unique_provenance_locations':len({json.dumps(x,sort_keys=True) for x in prov['source_rows']}),
        'documented_selection':prov['selection'],'documented_source':prov['source'],'upstream_redownloaded_in_this_run':False,
    }
    assert result['raw_rows']==result['cleaned_rows']==result['left_join_review_rows']==10000
    assert result['unmatched_parent_asins']==result['raw_exact_duplicates']==result['cleaned_exact_duplicates']==result['duplicate_metadata_keys']==0
    assert result['original_prefix_preserved'] and result['cleaned_source_references_unique_complete'] and all(result['checksums_match'].values())
    return result
if __name__=='__main__':
    result=run();print(json.dumps(result,indent=2));(ROOT/'verification/metadata-review-counts.json').write_text(json.dumps(result,indent=2)+'\n')
