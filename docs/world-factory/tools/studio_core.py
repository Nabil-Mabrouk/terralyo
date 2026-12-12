"""Primitives locales de référence, sans appels réseau ni moteur de jeu.
Budget mono-devise, tarifs unitaires déjà normalisés. Le routeur réel doit
faire les mappings provider, calculer une borne haute et gérer la facture.
"""
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, sqlite3, os, tempfile, time


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def store_blob(source, root):
    """Store exact bytes; verify result, never overwrite a published blob."""
    source, root = Path(source), Path(root)
    digest = file_hash(source)
    target = root / digest[:2] / digest
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if file_hash(target) != digest: raise ValueError('corrupt blob')
        return target
    fd, tmp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as out, source.open('rb') as inp:
            for block in iter(lambda: inp.read(1024*1024), b''): out.write(block)
            out.flush(); os.fsync(out.fileno())
        if file_hash(tmp) != digest: raise ValueError('source changed while copying')
        try: os.link(tmp, target)  # atomic publication, no clobber
        except FileExistsError: pass
        if file_hash(target) != digest: raise ValueError('corrupt blob')
    finally:
        os.unlink(tmp)
    return target


def impact(edges, changes):
    """Typed propagation. Caller must add spatial/bake dependencies; cycles terminate."""
    outgoing = defaultdict(list)
    for e in edges: outgoing[e['source']].append(e)
    seen = defaultdict(set)
    queue = deque((node, field) for node, fields in changes.items() for field in fields)
    while queue:
        node, field = queue.popleft()
        if field in seen[node]: continue
        seen[node].add(field)
        for edge in outgoing[node]:
            if field == 'all' or field in edge['when'] or 'all' in edge['when']:
                queue.extend((edge['target'], new) for new in edge['emits'])
    return {k: sorted(v) for k,v in sorted(seen.items())}


def money(value):
    d = Decimal(str(value))
    if not d.is_finite() or d < 0: raise ValueError('nonnegative finite amount required')
    return d


def usage_cost(quantities, unit_prices):
    """Input buckets MUST be disjoint; no unknown category or guessed price."""
    if not quantities: raise ValueError('missing usage')
    return sum((money(q)*money(unit_prices[k]) for k,q in quantities.items()), Decimal('0'))


class Ledger:
    """SQLite serialized reservation and settlement; one currency per database.
    Caller supplies all budget scope IDs and a trusted rate version.
    Open/unknown reservations remain charged to budget until resolved.
    """
    def __init__(self, path):
        self.path = str(path)
        with self.connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS limits(scope TEXT PRIMARY KEY, cap TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, scopes TEXT NOT NULL, bound TEXT NOT NULL,
            status TEXT NOT NULL, actual TEXT, rate_id TEXT NOT NULL, provider_key TEXT UNIQUE,
            usage TEXT, created TEXT NOT NULL, settled TEXT);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
            at TEXT NOT NULL, type TEXT NOT NULL, payload TEXT NOT NULL);''')
    def connect(self):
        return sqlite3.connect(self.path, timeout=30)
    def set_limit(self, scope, cap):
        with self.connect() as c:
            c.execute('INSERT INTO limits VALUES (?,?) ON CONFLICT(scope) DO UPDATE SET cap=excluded.cap',(scope,str(money(cap))))
    def _used(self,c,scope):
        actual=Decimal(0); reserved=Decimal(0); unknown=0
        for scopes,bound,status,cost in c.execute('SELECT scopes,bound,status,actual FROM calls'):
            if scope not in json.loads(scopes): continue
            if status=='settled': actual+=money(cost)
            elif status in ('reserved','unknown'):
                reserved+=money(bound); unknown+=status=='unknown'
        return actual,reserved,unknown
    def reserve(self, call_id, scopes, bound, rate_id):
        bound=money(bound); scopes=sorted(set(scopes))
        if not scopes or not rate_id or bound <= 0: raise ValueError('scope, rate and positive bound required')
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            old=c.execute('SELECT scopes,bound,rate_id,status FROM calls WHERE id=?',(call_id,)).fetchone()
            if old:
                if (json.loads(old[0]),money(old[1]),old[2])!=(scopes,bound,rate_id): raise ValueError('reservation id conflict')
                # Refuse a duplicate authorization: existing request may already have been sent.
                raise ValueError('reservation already exists; reconcile before dispatch')
            for scope in scopes:
                row=c.execute('SELECT cap FROM limits WHERE scope=?',(scope,)).fetchone()
                if row is None: raise ValueError('missing cap: '+scope)
                a,r,u=self._used(c,scope)
                if u or a+r+bound>money(row[0]): raise ValueError('budget blocked: '+scope)
            c.execute('INSERT INTO calls(id,scopes,bound,status,rate_id,created) VALUES (?,?,?,?,?,?)',
                      (call_id,json.dumps(scopes),str(bound),'reserved',rate_id,now()))
    def mark_unknown(self,call_id):
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            n=c.execute("UPDATE calls SET status='unknown' WHERE id=? AND status IN ('reserved','unknown')",(call_id,)).rowcount
            if n!=1: raise ValueError('no open reservation')
    def settle(self,call_id,quantities,unit_prices,rate_id,provider_key):
        if not provider_key: raise ValueError('provider account/request key required')
        actual=usage_cost(quantities,unit_prices)
        serialized=json.dumps(quantities,sort_keys=True)
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT bound,status,actual,rate_id,provider_key,usage FROM calls WHERE id=?',(call_id,)).fetchone()
            if not row or row[3]!=rate_id: raise ValueError('unknown reservation or rate mismatch')
            if row[1]=='settled':
                if money(row[2])!=actual or row[4]!=provider_key or row[5]!=serialized: raise ValueError('settlement conflict')
                return actual, actual>money(row[0])
            c.execute("UPDATE calls SET status='settled',actual=?,provider_key=?,usage=?,settled=? WHERE id=?",(str(actual),provider_key,serialized,now(),call_id))
            # Overrun is recorded, not silently clipped. Supervisor must halt/escalate.
            return actual, actual>money(row[0])
    def summary(self,scope):
        with self.connect() as c:
            c.execute('BEGIN')
            row=c.execute('SELECT cap FROM limits WHERE scope=?',(scope,)).fetchone()
            if not row: raise ValueError('missing cap')
            a,r,u=self._used(c,scope); cap=money(row[0])
            return {'cap':str(cap),'estimated_from_usage':str(a),'reserved':str(r),'unknown':u,'available':str(cap-a-r)}
    def emit(self,run_id,event_type,payload):
        # Caller must redact secrets before sending payload.
        with self.connect() as c:
            cur=c.execute('INSERT INTO events(run_id,at,type,payload) VALUES (?,?,?,?)',(run_id,now(),event_type,json.dumps(payload,ensure_ascii=False)))
            return cur.lastrowid
    def events_since(self,run_id,sequence=0):
        with self.connect() as c:
            return [{'sequence':s,'at':at,'type':t,'payload':json.loads(p)} for s,at,t,p in c.execute('SELECT seq,at,type,payload FROM events WHERE run_id=? AND seq>? ORDER BY seq',(run_id,sequence))]


def now(): return datetime.now(timezone.utc).isoformat()


def progress(tasks):
    """Weighted accepted tasks; no elapsed-time guess."""
    weights=[(money(t['weight']),t['status']) for t in tasks]
    total=sum((w for w,_ in weights),Decimal(0))
    accepted=sum((w for w,s in weights if s=='succeeded'),Decimal(0))
    return {'accepted_weight':str(accepted),'total_weight':str(total),'percent':str(100*accepted/total) if total else None}
