"""Antrean pekerjaan dan proses transkripsi."""
import os
import queue
import subprocess
import threading
import uuid

import imageio_ffmpeg
import numpy as np
from faster_whisper import WhisperModel

from .diarization import diarize, pick_speaker

try:
    from faster_whisper import BatchedInferencePipeline  # faster-whisper >= 1.1
except ImportError:
    BatchedInferencePipeline = None

MODELS = {'base', 'small', 'large-v3-turbo'}
CPUS = os.cpu_count() or 4
THREADS = min(CPUS, max(4, CPUS // 2))

jobs = {}             # id -> status pekerjaan
models = {}           # model yang sudah dimuat
work = queue.Queue()  # diproses satu per satu sesuai urutan


def submit(path, model_name, language, use_diarization, num_speakers):
    job_id = uuid.uuid4().hex
    jobs[job_id] = {'status': 'Menunggu antrean', 'progress': 0, 'segments': [], 'done': False, 'error': None}
    work.put((job_id, path, model_name, language, use_diarization, num_speakers))
    return job_id


def load_audio(path):
    """Ubah file audio/video apa pun menjadi sinyal mono 16 kHz lewat ffmpeg."""
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-i', path, '-vn',
           '-ac', '1', '-ar', '16000', '-f', 's16le', '-']
    flags = 0x08000000 if os.name == 'nt' else 0  # sembunyikan jendela ffmpeg
    proc = subprocess.run(cmd, capture_output=True, creationflags=flags)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError('Tidak bisa membaca suara dari file ini')
    return np.frombuffer(proc.stdout, np.int16).astype(np.float32) / 32768.0


def get_model(name):
    if name not in models:
        models[name] = WhisperModel(name, device='cpu', compute_type='int8', cpu_threads=THREADS)
    return models[name]


def run_whisper(model, audio, model_name, language, word_timestamps):
    options = dict(language=language or None, vad_filter=True, word_timestamps=word_timestamps,
                   beam_size=5 if model_name == 'large-v3-turbo' else 1)
    if BatchedInferencePipeline:
        return BatchedInferencePipeline(model=model).transcribe(
            audio, batch_size=8, without_timestamps=False, **options)
    return model.transcribe(audio, condition_on_previous_text=False, **options)


def add_segment(blocks, seg, turns, state):
    """Masukkan satu segmen ke blok [detik_mulai, teks, pembicara]."""
    if turns and seg.words:
        pieces = [(w.start, w.end, w.word) for w in seg.words]
    else:
        pieces = [(seg.start, seg.end, ' ' + seg.text.strip())]
    raws = [pick_speaker(turns, p[0], p[1]) if turns else None for p in pieces]
    # satu kata yang terjepit di antara pembicara yang sama dianggap milik mereka
    for i in range(1, len(raws) - 1):
        if raws[i - 1] is not None and raws[i - 1] == raws[i + 1] != raws[i]:
            raws[i] = raws[i - 1]
    names = state['names']
    for (start, end, word), raw in zip(pieces, raws):
        if raw is None:
            raw = state['last_raw']
        if raw is not None:
            names.setdefault(raw, f'Speaker_{len(names) + 1:02d}')
        who = names.get(raw, '')
        state['last_raw'] = raw
        # satu blok = satu pembicara yang bicara terus tanpa jeda panjang
        if (blocks and start - state['last_end'] < 2.0 and len(blocks[-1][1]) < 500
                and blocks[-1][2] == who):
            blocks[-1][1] += word
        else:
            blocks.append([start, word.strip(), who])
        state['last_end'] = end


def transcribe(job_id, path, model_name, language, use_diarization, num_speakers):
    job = jobs.get(job_id)
    try:
        if job is None:  # dibatalkan saat masih antre
            return
        job['status'] = 'Menyiapkan model (pertama kali perlu mengunduh)'
        model = get_model(model_name)
        job['status'] = 'Membaca rekaman'
        audio = load_audio(path)
        turns, base, span = [], 0, 99
        if use_diarization:
            job['status'] = 'Memisahkan pembicara'
            turns = diarize(audio, num_speakers, THREADS,
                            lambda f: job.update(progress=int(f * 40)))
            base, span = 40, 59
        job['status'] = 'Mentranskrip'
        segments, info = run_whisper(model, audio, model_name, language, bool(turns))
        state = {'names': {}, 'last_raw': None, 'last_end': 0}
        for seg in segments:
            if job_id not in jobs:
                return
            add_segment(job['segments'], seg, turns, state)
            job['progress'] = min(99, base + int(seg.end / info.duration * span))
        job.update(progress=100, status='Selesai', done=True)
    except Exception as e:
        job.update(error=str(e), done=True)
    finally:
        os.remove(path)


def worker():
    while True:
        transcribe(*work.get())


threading.Thread(target=worker, daemon=True).start()
