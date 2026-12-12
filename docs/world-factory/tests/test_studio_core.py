import json, tempfile, unittest, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from studio_core import Ledger, impact, store_blob, canonical_hash, usage_cost, progress

class CoreTests(unittest.TestCase):
    def test_hash_and_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a'; b=Path(d)/'b'; a.write_bytes(b'asset'); b.write_bytes(b'asset')
            self.assertEqual(store_blob(a,Path(d)/'blobs'),store_blob(b,Path(d)/'blobs'))
        self.assertEqual(canonical_hash({'a':1,'b':2}),canonical_hash({'b':2,'a':1}))
    def test_impact_material(self):
        data=json.loads((ROOT/'examples/dependencies.example.json').read_text())
        self.assertEqual(sorted(impact(data['edges'],data['changes'])),sorted(data['expected_impacted']))
        self.assertEqual(set(impact(data['edges'],{'audio':['audio']})),{'audio','audio_bus','audio_test'})
        self.assertEqual(set(impact(data['edges'],{'facade':['bounds']})),{'facade','collision','nav','npc_routes'})
    def test_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'cost.db'); l.set_limit('run:R','0.10'); l.set_limit('game:G','0.10')
            scopes=['run:R','game:G']; l.reserve('a',scopes,'.08','rate')
            with self.assertRaises(ValueError): l.reserve('b',scopes,'.03','rate')
            l.mark_unknown('a')
            with self.assertRaises(ValueError): l.reserve('c',scopes,'.01','rate')
            q={'output':3}; rates={'output':'.01'}
            self.assertEqual(l.settle('a',q,rates,'rate','p:acct:1'),(Decimal('.03'),False))
            self.assertEqual(l.settle('a',q,rates,'rate','p:acct:1'),(Decimal('.03'),False))
            self.assertEqual(Decimal(l.summary('run:R')['available']),Decimal('.07'))
            l.reserve('b',scopes,'.02','rate')
            self.assertEqual(l.settle('b',{'output':8},rates,'rate','p:acct:2'),(Decimal('.08'),True))
            with self.assertRaises(ValueError): l.reserve('c',scopes,'.01','rate')
    def test_concurrent_budget(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'cost.db');l.set_limit('run:R','1')
            def worker(i):
                try:l.reserve(str(i),['run:R'],'.6','test');return True
                except ValueError:return False
            with ThreadPoolExecutor(max_workers=2) as pool: self.assertEqual(sum(pool.map(worker,range(2))),1)
    def test_usage(self):
        rates=json.loads((ROOT/'examples/rates.synthetic.json').read_text())
        usage=json.loads((ROOT/'examples/usage.example.json').read_text())
        self.assertEqual(usage_cost(usage['quantities'],rates['unit_prices']),Decimal(usage['expected_calculated_usd']))
        with self.assertRaises(KeyError):usage_cost({'unknown':1},rates['unit_prices'])
    def test_events_and_progress(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'cost.db');seq=l.emit('r','heartbeat',{});l.emit('r','task_started',{})
            self.assertEqual(len(l.events_since('r',seq)),1)
        self.assertEqual(Decimal(progress([{'weight':2,'status':'succeeded'},{'weight':3,'status':'failed'}])['percent']),Decimal(40))

if __name__=='__main__':unittest.main()
