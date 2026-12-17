"""Transkrip Kuliah: web transkrip audio/video yang berjalan di komputer sendiri.

frontend/  tampilan (HTML, CSS, JavaScript)
backend/   proses transkripsi, pemisah pembicara, dan ekspor Word
app.py     rute web
"""
import os
import tempfile
import threading
import webbrowser

from flask import Flask, jsonify, request, send_file

from backend import transcriber
from backend.exporter import build_docx

app = Flask(__name__, static_folder='frontend', static_url_path='/static')


@app.get('/')
def index():
    return app.send_static_file('index.html')


@app.post('/upload')
def upload():
    file = request.files.get('file')
    model_name = request.form.get('model', 'small')
    if not file or model_name not in transcriber.MODELS:
        return jsonify(error='File atau model tidak valid'), 400
    fd, path = tempfile.mkstemp(suffix=os.path.splitext(file.filename)[1])
    os.close(fd)
    file.save(path)
    count = request.form.get('speakers', '').strip()
    job_id = transcriber.submit(
        path, model_name,
        request.form.get('language', 'id'),
        request.form.get('diarize') == '1',
        int(count) if count.isdigit() and int(count) > 0 else -1)
    return jsonify(id=job_id)


@app.get('/status/<job_id>')
def status(job_id):
    job = transcriber.jobs.get(job_id)
    if not job:
        return jsonify(error='Pekerjaan tidak ditemukan'), 404
    # kirim hanya blok baru (dan blok terakhir yang masih bisa bertambah)
    start = max(0, request.args.get('from', 0, type=int))
    return jsonify({**job, 'segments': job['segments'][start:]})


@app.delete('/job/<job_id>')
def remove_job(job_id):
    transcriber.jobs.pop(job_id, None)
    return jsonify(ok=True)


@app.post('/docx')
def make_docx():
    data = request.get_json()
    title = (data.get('title') or 'Transkrip').strip()
    return send_file(build_docx(title, data.get('blocks', [])), as_attachment=True,
                     download_name=f'{title}-transkrip.docx',
                     mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')


if __name__ == '__main__':
    threading.Timer(1.5, lambda: webbrowser.open('http://127.0.0.1:5000')).start()
    app.run(host='127.0.0.1', port=5000, threaded=True)
