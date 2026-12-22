#!/usr/bin/env python3
"""Build site/src/data/register-entries.json from the triage files (one entry per CONFIRMED / CORRECTED hit).

Source: _scans/_reads/triage/*.md, written by the triage pass (every hit settled on the original image).
Lines look like:  HIT <WP>_<chunk> #n | image NNNN L/R | VERDICT | spelling | event | date | page, entry | names | notes
Only CONFIRMED / CORRECTED hits become entries (status "confirmed"); UNREADABLE ones are counted as unsettled; LOOKALIKE and
DUPLICATE are dropped. A reader lead that was never triaged is never published.
Only forms of the name (Defranceschi, De Franceschi, da Franceschi, Defrancesco, Kalanj, Kovačina ...) are written: plain Franceschi, house bynames, Franceski and look-alikes are not.
Living rule: no entry dated at or after the living cutoff (this year - 80) is written.
Forms are judged after the scribe's line-break hyphens are taken out («De-/franceschi», «Defran-/ceschi»), and a -ski ending counts when it
follows de/di/da («Defranceski» is the Atlas's own same-family form; a bare «Franceski» is not). A hit that says «same entry as #n» is not a second
event: its people are added to entry n. Readings the triage got wrong on the image are corrected in data/register-entry-overrides.json (each with
its reason), never by hand in the output.
Run:  python3 -I scripts/build-register-entries.py [--scans DIR] [--check]
"""
import sys, os, re, json, glob, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'site/src/data/register-entries.json')
OVERRIDES = os.path.join(ROOT, 'data/register-entry-overrides.json')
SCANS = os.path.expanduser('/Volumes/DJ - Crucial - 4TB-SSD/Claude Projects/Family Projects/_scans')
if '--scans' in sys.argv: SCANS = sys.argv[sys.argv.index('--scans') + 1]
CUTOFF = datetime.date.today().year - 80
MONTHS = {'jan':1,'gen':1,'feb':2,'mar':3,'apr':4,'mag':5,'may':5,'jun':6,'giu':6,'jul':7,'lug':7,'aug':8,'ago':8,'sep':9,'sept':9,'set':9,
          'oct':10,'ott':10,'nov':11,'dec':12,'dic':12,'8bris':10,'9bris':11,'xbris':12,'7bris':9,'7bre':9,'8bre':10,'9bre':11,'xbre':12,'10bre':12}
ROLES = ['child','father','mother','groom','bride','deceased','godfather','godmother','patrini','patrinus','godparents','godparent','witnesses','witness',
         'baptiser','baptised by','buried by','priest','parochus','midwife','husband','wife','widow','widower','son','daughter']

def iso(d):
    y = re.search(r'\b(1[5-9]\d\d)\b', d or '')
    if not y: return None, None
    yr = int(y.group(1)); m = None; dd = None
    for tok in re.findall(r"[A-Za-z0-9]+", d):
        t = tok.lower()
        if t in MONTHS or t[:3] in MONTHS:
            m = MONTHS.get(t) or MONTHS.get(t[:3]); break
    dm = re.search(r'\b(\d{1,2})\b', re.sub(r'\b1[5-9]\d\d\b', '', d))
    if dm: dd = int(dm.group(1))
    s = f'{yr:04d}'
    if m: s += f'-{m:02d}'
    if m and dd and 1 <= dd <= 31: s += f'-{dd:02d}'
    return yr, s

def people(txt):
    out = []
    for part in re.split(r';\s*', txt or ''):
        part = part.strip()
        if not part: continue
        role = ''; name = part
        low = part.lower()
        for r in sorted(ROLES, key=len, reverse=True):
            if low.startswith(r + ' '):
                role = r; name = part[len(r):].strip(); break
        out.append({'role': role or 'named', 'name': re.sub(r'\s+', ' ', name).strip(' .')})
    return out

def volumes():
    q = json.load(open(os.path.join(SCANS, '_plans/defranceski-queue.json')))
    v = {}
    for g in q['groups']:
        for x in g['list']: v[x['waypoint']] = x
    return v

def main():
    vols = volumes()
    try: places = {p['slug']: p['name'] for p in json.load(open(os.path.join(ROOT, 'site/src/data/places.json')))}
    except Exception: places = {}
    entries, volout, unsettled = [], {}, {}
    for f in sorted(glob.glob(os.path.join(SCANS, '_reads/triage/*.md'))):
        txt = open(f).read()
        if 'TRIAGE COMPLETE: yes' not in txt:
            print('skip (not complete):', os.path.basename(f)); continue
        for line in txt.splitlines():
            if not line.startswith('HIT '): continue
            c = [s.strip() for s in line.split(' | ')]
            if len(c) == 7 and re.search(r'spelling "', c[2]):  # the spelling written into the verdict cell, no column of its own
                c = c[:2] + [c[2].split()[0], re.search(r'spelling "([^"]+)"', c[2]).group(1)] + c[3:5] + [''] + c[5:]
            if len(c) == 7: c.insert(6, '')  # a line with no page/entry field
            if len(c) < 8: print('short line', line[:80]); continue
            m = re.match(r'HIT (\S+?)_(\d+) #(\d+)', c[0]); im = re.match(r'image (\d+)\s*([LR])?', c[1])
            if not (m and im): print('bad head', c[0], c[1]); continue
            wp, chunk, n = m.group(1), m.group(2), m.group(3); image = int(im.group(1)); side = im.group(2) or ''
            verdict = c[2].split()[0].rstrip(',;').upper()
            if verdict == 'UNREADABLE': unsettled[wp] = unsettled.get(wp, 0) + 1
            if verdict not in ('CONFIRMED', 'CORRECTED'): continue
            form = re.sub(r'^"|"$', '', c[3].split(' (')[0]).replace(' / ', '').strip('"')
            form = re.sub(r'-/\s*', '', form)  # the scribe's line break: «De-/franceschi» is «Defranceschi»
            flat = re.sub(r"[-/\s\[\]()?]+", '', form).lower()   # also bracketed or doubtful letters: De[fr]anceschi, Defran?sjki
            if not re.search(r"(de|da|di)'?franc|d'franc|defanc|defran\w{0,3}sjki|kalan|kovačin|kovacin", flat) or re.search(r'calan|kalač', flat): continue
            if re.search(r'francesk', flat) and not re.search(r'(de|da|di)francesk', flat): continue  # a bare Franceski is not the name
            ref = re.match(r'same entry as #(\d+)', c[4])
            if ref:  # one entry read through several cells: its people join the first hit, no second event
                tgt = next((e for e in entries if e['id'] == f'{wp}-{chunk}-{ref.group(1)}'), None)
                if tgt:
                    t7 = c[3].strip('"') if c[7].startswith('notes:') else re.sub(r'^father of the groom: ', 'father ', c[7])
                    for pp in people(t7):
                        if pp['name'] and all(pp['name'] != q['name'] for q in tgt['people']): tgt['people'].append(pp)
                    continue
            yr, d_iso = iso(c[5])
            if yr is None or yr >= CUTOFF: continue
            pg = re.search(r'(?:page|p\.)\s+([\w/ ]+?)(?:,|$)', c[6]); en = re.search(r'entry\s+(\w+)', c[6])
            v = vols.get(wp, {}); parish = v.get('parish', ''); arks = None
            try: arks = json.load(open(os.path.join(SCANS, wp, 'arks.json')))
            except Exception: pass
            ark = arks[image - 1] if arks and 0 < image <= len(arks) else None
            grade = 'doc'
            entries.append({
                'id': f'{wp}-{chunk}-{n}', 'wp': wp, 'image': image, 'side': side,
                'event': (c[4].split()[0].lower() if c[4] else 'entry'),
                'date': re.sub(r'\s*[(,].*', '', c[5]).strip(), 'date_iso': d_iso, 'year': yr,
                'form': form,
                'page': pg.group(1).strip() if pg else '', 'entry': en.group(1) if en else '',
                'people': people(c[7]), 'note': ' | '.join(c[8:])[:500], 'grade': grade, 'status': 'confirmed', 'ark': ark,
            })
            volout.setdefault(wp, {'title': v.get('title', wp), 'place': places.get(parish, parish.title()), 'placeSlug': parish,
                                   'from': v.get('from'), 'to': v.get('to'), 'note': '', 'read': 'entries that name the family, checked on the page'})
    # readings the triage got wrong on the image, corrected with their reasons (data/register-entry-overrides.json)
    ov = json.load(open(OVERRIDES)) if os.path.exists(OVERRIDES) else {}
    byid = {e['id']: e for e in entries}
    for eid, o in ov.items():
        if eid.startswith('_'): continue
        e = byid.get(eid)
        if not e: print('override for an entry not built:', eid); continue
        if o.get('drop'): entries.remove(e); continue   # a triage verdict the page does not bear out: the entry is not published
        for k, v in (o.get('set') or {}).items(): e[k] = v
        for a, b in o.get('replace') or []:
            hit = False
            for pp in e['people']:
                if a in pp['name']: pp['name'] = pp['name'].replace(a, b); hit = True
            if a in (e.get('note') or ''): e['note'] = e['note'].replace(a, b); hit = True
            if not hit: print('override text not found:', eid, a)
        if o.get('note'): e['note'] = (e['note'] + ' | ' if e.get('note') else '') + o['note']
    for wp, n in unsettled.items():
        if wp in volout: volout[wp]['unsettled'] = n
    for wp, v in volout.items():
        k = sum(1 for e in entries if e['wp'] == wp)
        v['note'] = f"{k} entries in this book name the family, each read on the original image and checked against the scribe's own hand."
    json.dump({'volumes': volout, 'entries': entries}, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(len(entries), 'entries in', len(volout), 'volumes ->', os.path.relpath(OUT, ROOT))

main()
