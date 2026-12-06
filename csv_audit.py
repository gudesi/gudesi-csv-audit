#!/usr/bin/env python3
"""CSV cleanup and audit, Python 3.9+, standard library only."""
import argparse, csv, json, pathlib, re, hashlib

def clean(source, out, *, trim=False, keys=(), required=()):
    source, out = pathlib.Path(source), pathlib.Path(out)
    if out.exists(): raise ValueError('Output directory already exists; choose a new directory.')
    if source.stat().st_size > 5_000_000: raise ValueError('Input exceeds 5 MB limit.')
    with source.open(encoding='utf-8-sig', newline='') as f:
        reader=csv.reader(f, strict=True)
        header=next(reader, None)
        if not header or any(not x.strip() for x in header) or len(set(header))!=len(header):
            raise ValueError('Missing, blank, or duplicate headers.')
        if len(header)>50: raise ValueError('Maximum 50 columns.')
        if not set(keys+required).issubset(header): raise ValueError('Unknown key or required field.')
        ki=[header.index(x) for x in keys]; ri=[header.index(x) for x in required]
        seen={}; key_seen={}; kept=[]; issues=[]; removed=0; trimmed=0; total=0; formula=0
        for idx,row in enumerate(reader,2):
            total+=1
            if total>20000: raise ValueError('Maximum 20,000 records.')
            if len(row)!=len(header): raise ValueError(f'Wrong column count at logical record {idx}.')
            if any('\x00' in c for c in row): raise ValueError(f'NUL character at record {idx}.')
            new=[c.strip() for c in row] if trim else row[:]
            changed=[header[i] for i,(a,b) in enumerate(zip(row,new)) if a!=b]
            if changed:
                trimmed+=len(changed); issues.append({'row':idx,'type':'trim','columns':changed})
            dangerous=[header[i] for i,c in enumerate(new) if re.match(r'^[\s\ufeff]*[=+@-]',c) or c.startswith(('\t','\r','\n'))]
            if dangerous: formula+=1; issues.append({'row':idx,'type':'spreadsheet_formula_review','columns':dangerous})
            missing=[header[i] for i in ri if not new[i].strip()]
            if missing: issues.append({'row':idx,'type':'missing_required','columns':missing})
            t=tuple(new)
            if t in seen:
                removed+=1; issues.append({'row':idx,'type':'exact_duplicate_removed','first_row':seen[t]}); continue
            seen[t]=idx
            if ki:
                k=tuple(new[i] for i in ki)
                if all(x.strip() for x in k):
                    if k in key_seen: issues.append({'row':idx,'type':'conflicting_key_retained','first_row':key_seen[k]})
                    else: key_seen[k]=idx
                else: issues.append({'row':idx,'type':'blank_key_retained'})
            kept.append(new)
    report={'input_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'input_rows':total,'output_rows':len(kept),'removed_exact_duplicates':removed,'trimmed_cells':trimmed,'formula_review_rows':formula,'rules':{'trim':trim,'keys':keys,'required':required},'issues':issues,'warning':'CSV preserves text, including formula-like values. Inspect flagged rows before importing into spreadsheet software. Import identifiers as text to retain leading zeros.'}
    assert total==len(kept)+removed
    out.mkdir(parents=True)
    with (out/'cleaned.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f); w.writerow(header); w.writerows(kept)
    (out/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source'); p.add_argument('out'); p.add_argument('--trim',action='store_true'); p.add_argument('--key',action='append',default=[]); p.add_argument('--required',action='append',default=[])
    a=p.parse_args()
    try:
        r=clean(a.source,a.out,trim=a.trim,keys=tuple(a.key),required=tuple(a.required)); print(json.dumps({k:v for k,v in r.items() if k!='issues'},ensure_ascii=False,indent=2))
    except (ValueError,OSError,csv.Error) as e: p.exit(1,f'Error: {e}\n')
