import hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'tools'))
from make_live_fixture import make_fixture
from web_protocol import replay
class FixtureTest(unittest.TestCase):
    def test_geometry_and_events(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp);snapshot,events=make_fixture(path)
            before=replay(snapshot,events[:2]);after=replay(before,events[2:])
            self.assertEqual(len(after['entities']),7);self.assertEqual(len(after['assets']),4);self.assertFalse(after['playable'])
            a={e['entity_id']:e for e in before['entities']};b={e['entity_id']:e for e in after['entities']}
            self.assertEqual([eid for eid in a if a[eid]!=b[eid]],['building-3'])
            for asset in after['assets'].values():
                raw=(path/'blobs'/(asset['sha256']+'.glb')).read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),asset['sha256']);self.assertEqual(len(raw),asset['size_bytes'])
                magic,version,length=struct.unpack_from('<4sII',raw);self.assertEqual((magic,version,length),(b'glTF',2,len(raw)))
                size,kind=struct.unpack_from('<I4s',raw,12);self.assertEqual(kind,b'JSON');doc=json.loads(raw[20:20+size]);self.assertEqual(doc['accessors'][0]['count'],24);self.assertEqual(doc['accessors'][2]['count'],36)
if __name__=='__main__':unittest.main()
