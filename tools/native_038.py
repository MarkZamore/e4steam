"""Reuse verified native UI classes only where all three upstream classes are unchanged."""
from pathlib import Path
import json, sys, zipfile
import native_ui_v2 as ui

def stage(root):
    source = json.loads((ui.ROOT / ui.META).read_bytes())
    rows = json.loads(Path(__file__).with_suffix('.json').read_bytes())
    for row in rows:
        old, new, built = [root / item['name'] for item in row]
        for item, path in zip(row, [old, new, built]):
            if ui.prior.sha(path.read_bytes()) != item['sha256']:
                raise ValueError('Unexpected input: ' + path.name)
        with zipfile.ZipFile(old) as baseline, zipfile.ZipFile(new) as incoming:
            for entry in ui.CHANGED - {ui.prior.MIXINS}:
                if baseline.read(entry) != incoming.read(entry):
                    raise ValueError('Rebuild from updated upstream source: ' + entry)
        output = root / 'native' / new.name.replace('.jar', '-lanmc-native-ui.2.jar')
        proof = ui.derive(new, built, output, row[1]['sha256'], source)
        proof.update(sha256=ui.prior.sha(output.read_bytes()), sizeBytes=output.stat().st_size)
        output.with_suffix('.json').write_text(json.dumps(proof, indent=2), encoding='utf8')
        print(output.name, proof['unchangedOriginalEntries'])

if __name__ == '__main__':
    stage(Path(sys.argv[1]))
