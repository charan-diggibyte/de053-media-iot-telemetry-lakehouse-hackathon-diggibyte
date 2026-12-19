"""Deterministic media player telemetry. The controlled clock makes freshness replayable."""
import csv
import hashlib
import io
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEADER = "event_id,device_id,event_time,region,latency_ms,buffer_ms,expected_anomaly"
START = datetime(2026, 12, 19, 5, 50, tzinfo=timezone.utc)


def files():
    rng = random.Random(5301)
    for fmt, mean in [('csv', 100), ('jsonl', 145)]:
        for batch, size in [('baseline', 600), ('incident', 120)]:
            now = START + timedelta(minutes=20 if batch == 'incident' else 0)
            records = []
            for i in range(size):
                high = batch == 'incident' and i in (4, 19, 40, 76, 103)
                latency = mean + (180 if high else 0) + round(rng.gauss(0, 12))
                event = now - timedelta(seconds=rng.randrange(10, 540))
                if i == 7 and batch == 'incident':
                    event -= timedelta(minutes=40)
                row = dict(event_id=f'{fmt}-{batch}-{i:04}', device_id=f'{fmt}-tv-{i%150:03}',
                           event_time=event.isoformat(), region=('Mumbai','Chennai','Delhi')[i%3],
                           latency_ms=latency, buffer_ms=900 if high else rng.choice([0,0,0,0,20,50]),
                           expected_anomaly=int(high))
                if fmt == 'jsonl' and batch == 'incident':
                    row['firmware_version'] = '2.1'
                records.append(row)
            if batch == 'baseline':
                prior = records[0].copy()
            else:
                records.extend([prior, records[3].copy(), dict(records[6], latency_ms=778),
                                dict(records[8], event_id=fmt+'-bad', latency_ms='invalid'),
                                dict(records[9], event_id=fmt+'-missing', device_id='')])
            if fmt == 'csv':
                buf = io.StringIO()
                writer = csv.DictWriter(buf, HEADER.split(','), lineterminator='\n')
                writer.writeheader()
                writer.writerows(records)
                payload = buf.getvalue()
            else:
                payload = ''.join(json.dumps(r, separators=(',', ':')) + '\n' for r in records)
                if batch == 'incident':
                    payload += '{"event_id":"broken",\n'
            yield batch, fmt, now, payload


def generate():
    folder = ROOT / 'samples'
    folder.mkdir(exist_ok=True)
    manifest = []
    for batch, fmt, now, payload in files():
        path = folder / f'{batch}.{fmt}'
        data = payload.encode()
        path.write_bytes(data)
        manifest.append(dict(batch=batch, source=fmt, file_name=path.name, arrived_at=now.isoformat(),
                             expected_rows=len(payload.splitlines())-int(fmt == 'csv'),
                             file_id=hashlib.sha256(data).hexdigest()))
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    return manifest


if __name__ == '__main__':
    print(generate())
