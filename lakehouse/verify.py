"""Read-only end-to-end assertions. Writes the evidence used by the README and the deck."""
import argparse
import json

from render_bundle import namespace, render
from runtime import ROOT, api, rows

QUERIES = {
    'runs': 'SELECT * FROM pipeline_run_log ORDER BY started_at',
    'files': 'SELECT * EXCEPT(file_id) FROM file_reconciliation ORDER BY file_name',
    'bronze': """SELECT 'csv_feed_lines' AS bronze_table, count(*) AS lines FROM csv_feed_lines
        UNION ALL SELECT 'json_feed_lines', count(*) FROM json_feed_lines""",
    'dq': 'SELECT * FROM dq_check_results ORDER BY check_order',
    'gold': 'SELECT * EXCEPT(published_at) FROM playback_health_hourly ORDER BY event_hour,region',
    'evaluation': 'SELECT * FROM anomaly_model_evaluation',
    'alerts': """SELECT event_id,source,device_id,region,latency_ms,expected_anomaly,
        round(mean_ms,2) mean_ms,round(sd_ms,2) sd_ms,round(z_score,2) z_score
        FROM latency_anomaly_scores WHERE prediction='HIGH' ORDER BY event_id""",
    'trace': """SELECT b.file_name,b.line_number,b.record_id,b.raw_line,s.event_id,s.region,
        g.event_hour,g.events,g.stalled_devices FROM csv_feed_lines b
        JOIN playback_events s USING(record_id) JOIN playback_health_hourly g
        ON s.region=g.region AND date_trunc('hour',s.event_time)=g.event_hour
        WHERE s.event_id='csv-incident-0004'""",
    'exceptions': """SELECT file_name,line_number,record_id,disposition,reason,severity,check_type,
        plain_english,raw_line FROM exception_queue ORDER BY priority_rank,file_name,line_number""",
    'ai': 'SELECT run_id,created_at,model,evidence,explanation FROM ai_incident_briefs',
    'reviews': """SELECT action_id,requested_at,mode,outcome,record_id,requested_by=session_user() AS same_user
        FROM operator_action_audit ORDER BY requested_at""",
    'integrity': """SELECT count(*) n,count(DISTINCT struct(source,event_id)) unique_keys,
        count_if(is_late) late, sum(buffer_ms) buffer_ms, count_if(source='csv') csv_rows,
        count_if(source='jsonl') json_rows FROM playback_events""",
    'registry': 'SELECT source,provider_name,file_format,owner_team FROM source_registry ORDER BY source',
}


def verify(catalog, require_review=True):
    objects = namespace(catalog)
    data = {key: rows(render(q, objects)) for key, q in QUERIES.items()}
    assert len(data['files']) == 4 and all(f['reconciled'] == 'true' for f in data['files'])
    for k, total in dict(observed=1451, accepted=1440, duplicates=4, conflicts=2, quarantined=5,
                         firmware_rows=124, late_rows=2).items():
        assert sum(int(f[k]) for f in data['files']) == total, k
    assert {b['bronze_table']: b['lines'] for b in data['bronze']} == {'csv_feed_lines': '725', 'json_feed_lines': '726'}
    counts = data['integrity'][0]
    assert counts['n'] == counts['unique_keys'] == '1440' and counts['late'] == '2'
    assert counts['csv_rows'] == counts['json_rows'] == '720'
    assert sum(int(r['events']) for r in data['gold']) == 1440
    assert sum(int(r['csv_events']) + int(r['json_events']) for r in data['gold']) == 1440
    assert sum(float(r['total_buffer_ms']) for r in data['gold']) == float(counts['buffer_ms']) == 27220
    status = {(d['check_type'], d['check_name']): (d['status'], d['records_affected']) for d in data['dq']}
    assert len(status) == 9 and not any(s == 'FAIL' for s, _ in status.values()), status
    assert status[('UNIQUENESS', 'Each reading is counted once')] == ('WARN', '6')
    assert status[('RECONCILIATION', 'Every promised line is accounted for')] == ('PASS', '0')
    assert len(data['exceptions']) == 11 and len(data['trace']) == 1
    assert all(e['check_type'] != 'UNKNOWN' for e in data['exceptions'])
    assert len(data['ai']) == 1 and data['ai'][0]['explanation']
    assert json.loads(data['ai'][0]['evidence'])['high_latency_events'] == len(data['alerts']) == 11
    assert [int(data['evaluation'][0][k]) for k in ('tp', 'fp', 'fn', 'tn', 'excluded')] == [10, 1, 0, 229, 0]
    if require_review:
        audit = data['reviews'][-1]
        assert audit['mode'] == 'DRY_RUN' and audit['record_id'] in {x['record_id'] for x in data['exceptions']}
        assert audit['same_user'] == 'true' and audit['outcome'] == 'RECORDED_NO_TELEMETRY_CHANGE'
    cases = [('baseline', 'SUCCESS', '2'), ('incident', 'WITH_EXCEPTIONS', '2'),
             ('missing', 'FAILED', None), ('incident', 'WITH_EXCEPTIONS', '0')]
    runs = iter(data['runs'])
    for batch, state, new in cases:
        record = next(r for r in runs if (r['batch'], r['status'], r['new_files']) == (batch, state, new))
        job = api('get', '/api/2.2/jobs/runs/get?run_id=' + record['run_id'])
        record['job_result'] = job['state']['result_state']
        record['tasks'] = [(t['task_key'], t['state'].get('result_state')) for t in job['tasks']]
        if batch == 'missing':
            assert record['category'] == 'MISSING_INPUT' and ('publish', 'UPSTREAM_FAILED') in record['tasks']
            assert ('failure', 'SUCCESS') in record['tasks']
        else:
            assert record['job_result'] == 'SUCCESS'
    (ROOT / 'playback-evidence.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    print('PASS: per-provider Bronze, Silver conformance, DQ scorecard, reconciliation, Gold, trace, '
          'evaluation, AI brief, retry/replay' + (' and operator review' if require_review else ''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', default='gurram_charan')
    parser.add_argument('--skip-review', action='store_true', help='before the first app review exists')
    args = parser.parse_args()
    verify(args.catalog, not args.skip_review)
