"""Local integration check using a disposable PostgreSQL schema and real ONNX inference."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np
import psycopg
from psycopg import sql
from app.store import DATABASE_URL, _CREATE_REPORTS


def main():
    schema = 'trackora_verify_' + uuid.uuid4().hex
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    process = None
    try:
        with psycopg.connect(DATABASE_URL, options=f'-c search_path={schema}') as conn:
            conn.execute(_CREATE_REPORTS)
            conn.execute("INSERT INTO reports (duration_seconds, frames_analyzed, potholes_detected, max_confidence, severity, detections) VALUES (1, 2, 0, 0, 'Low', '[]')")
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, PGOPTIONS=f'-c search_path={schema}', POTHOLE_SAMPLE_FPS='4', POTHOLE_MIN_TRACK_HITS='3')
        with tempfile.TemporaryDirectory() as folder:
            log = open(Path(folder) / 'server.log', 'w+')
            try:
                process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT, env=env, stdout=log, stderr=log)
                base = f'http://127.0.0.1:{port}'
                for _ in range(60):
                    try:
                        with urllib.request.urlopen(base + '/health', timeout=2) as response:
                            assert json.load(response)['detector'].startswith('onnx:')
                        break
                    except OSError:
                        if process.poll() is not None:
                            raise RuntimeError('Server exited; inspect server log')
                        time.sleep(.5)
                else:
                    raise RuntimeError('Server did not become ready')
                with urllib.request.urlopen(base + '/api/v1/reports') as response:
                    legacy = json.load(response)[0]
                assert legacy['detector'] is None and legacy['evidence_timestamp'] is None
                # Re-run migrations against the same schema to prove idempotence.
                subprocess.run([sys.executable, '-c', 'from app.store import init_db; init_db(); init_db()'], cwd=ROOT, env=env, check=True)
                image = cv2.imread(str(ROOT / 'data/sample-road.jpg'))
                if image is None:
                    raise RuntimeError('Missing data/sample-road.jpg smoke-test fixture')
                image = cv2.resize(image, (640, 480))
                reports = []
                for name, frame in [('blank', np.zeros_like(image)), ('static-road', image)]:
                    path = Path(folder) / (name + '.avi')
                    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 4, (640, 480))
                    assert writer.isOpened()
                    for _ in range(4):
                        writer.write(frame)
                    writer.release()
                    boundary = uuid.uuid4().hex
                    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="video"; filename="clip.avi"\r\nContent-Type: video/x-msvideo\r\n\r\n'.encode() + path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode())
                    request = urllib.request.Request(base + '/api/v1/potholes/detect', data=body, headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
                    with urllib.request.urlopen(request, timeout=60) as response:
                        report = json.load(response)
                    reports.append(report)
                    assert report['frames_analyzed'] == 4
                    assert report['potholes_detected'] == len({d['track_id'] for d in report['detections']})
                    assert report['evidence_timestamp'] in [0, .25, .5, .75]
                    if name == 'blank':
                        assert report['potholes_detected'] == 0 and report['severity'] == 'Low'
                    else:
                        assert report['potholes_detected'] > 0
                    with urllib.request.urlopen(base + report['thumbnail_url']) as response:
                        assert response.headers['Content-Type'] == 'image/jpeg'
                    print(name, {k: report[k] for k in ('potholes_detected', 'frames_analyzed', 'severity', 'evidence_timestamp')})
                with urllib.request.urlopen(base + '/api/v1/reports') as response:
                    saved = json.load(response)
                assert len(saved) == 3
                for report in reports:
                    row = next(r for r in saved if r['id'] == report['id'])
                    for key in ('evidence_timestamp', 'detector', 'detections', 'potholes_detected'):
                        assert row[key] == report[key]
                print('PASS: live uploads, persistence, media, legacy migration, repeated migration')
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read())
                raise
            finally:
                if process:
                    process.terminate()
                    process.wait(timeout=15)
                log.close()
                # Delete only media created by this disposable schema.
                with psycopg.connect(DATABASE_URL, options=f'-c search_path={schema}') as conn:
                    for (url,) in conn.execute('SELECT thumbnail_url FROM reports WHERE thumbnail_url IS NOT NULL'):
                        (ROOT / 'data/thumbnails' / Path(url).name).unlink(missing_ok=True)
    finally:
        with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


if __name__ == '__main__':
    main()
