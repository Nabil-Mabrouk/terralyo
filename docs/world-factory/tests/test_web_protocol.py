import json, sys, unittest, copy
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from web_protocol import apply_event, replay, ResyncRequired

class WireProtocolTests(unittest.TestCase):
    def setUp(self):
        self.snapshot=json.loads((root/'examples/web/snapshot.example.json').read_text())
        self.events=json.loads((root/'examples/web/event-stream.example.json').read_text())
    def test_replay_and_stable_separate(self):
        out=replay(self.snapshot,self.events)
        self.assertEqual((out['revision_id'],out['stable_revision_id'],out['event_watermark']),('r3','r2',6))
        self.assertEqual(out['entities'][0]['components']['audio']['gain'],0.2)
        self.assertEqual(len(self.snapshot['entities']),0)
    def test_duplicate(self):
        out=replay(self.snapshot,self.events)
        self.assertIs(apply_event(out,self.events[-1]),out)
    def test_gap(self):
        with self.assertRaises(ResyncRequired):apply_event(self.snapshot,self.events[1])
    def test_cross_branch(self):
        e=copy.deepcopy(self.events[0]);e['branch_id']='other'
        with self.assertRaises(ResyncRequired):apply_event(self.snapshot,e)
    def test_stale_base_atomic(self):
        s=replay(self.snapshot,self.events[:3]);before=copy.deepcopy(s)
        e=copy.deepcopy(self.events[3]);e['payload']['base_revision']='stale'
        with self.assertRaises(ResyncRequired):apply_event(s,e)
        self.assertEqual(s,before)
    def test_asset_binding_immutable(self):
        s=replay(self.snapshot,self.events[:3]);e=copy.deepcopy(self.events[3]);e['payload']['operations'].append({'op':'asset.bind','asset_ref':'cafe-007@1.0.0','asset':{'sha256':'b'*64,'size_bytes':1,'media_type':'model/gltf-binary'}})
        before=copy.deepcopy(s)
        with self.assertRaises(ResyncRequired):apply_event(s,e)
        self.assertEqual(s,before)
    def test_material_audio_preserve_ref(self):
        s=replay(self.snapshot,self.events[:2]);t=replay(s,self.events[2:])
        self.assertEqual(s['assets'],t['assets']);self.assertEqual(s['entities'][0]['transform'],t['entities'][0]['transform'])
    def test_missing_parent(self):
        s=replay(self.snapshot,self.events[:3]);e=copy.deepcopy(self.events[3]);e['payload']['operations'][0]['entity']['parent_id']='missing'
        with self.assertRaises(ResyncRequired):apply_event(s,e)
    def test_premature_stable(self):
        s=replay(self.snapshot,self.events[:2]);e=copy.deepcopy(self.events[4]);e['sequence']=3;e['payload']['revision_id']='r1'
        with self.assertRaises(ResyncRequired):apply_event(s,e)

if __name__=='__main__':unittest.main()
