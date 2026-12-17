"""Pemisahan pembicara dengan sherpa-onnx."""
import os
import tarfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, 'models')
SEG_URL = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/'
           'sherpa-onnx-pyannote-segmentation-3-0.tar.bz2')
EMB_URL = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/'
           '3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx')


def fetch_models():
    """Unduh model sekali saja, lalu simpan di folder models."""
    os.makedirs(MODEL_DIR, exist_ok=True)
    seg = os.path.join(MODEL_DIR, 'sherpa-onnx-pyannote-segmentation-3-0', 'model.onnx')
    emb = os.path.join(MODEL_DIR, 'speaker-embedding.onnx')
    if not os.path.exists(seg):
        tar_path = os.path.join(MODEL_DIR, 'seg.tar.bz2')
        urllib.request.urlretrieve(SEG_URL, tar_path)
        with tarfile.open(tar_path) as t:
            t.extractall(MODEL_DIR)
        os.remove(tar_path)
    if not os.path.exists(emb):
        urllib.request.urlretrieve(EMB_URL, emb + '.part')
        os.replace(emb + '.part', emb)
    return seg, emb


def diarize(audio, num_speakers, threads, on_progress):
    """Kembalikan daftar (mulai, selesai, id_pembicara)."""
    import sherpa_onnx
    seg, emb = fetch_models()
    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=seg),
            num_threads=threads),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=emb, num_threads=threads),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=num_speakers, threshold=0.5),
        min_duration_on=0.3,
        min_duration_off=0.5,
    )
    sd = sherpa_onnx.OfflineSpeakerDiarization(config)

    def callback(done, total):
        on_progress(done / max(total, 1))
        return 0

    result = sd.process(audio, callback=callback).sort_by_start_time()
    return [(r.start, r.end, r.speaker) for r in result]


def pick_speaker(turns, start, end):
    """Pembicara dengan tumpang tindih waktu terbanyak pada rentang ini."""
    overlap = {}
    for s, e, spk in turns:
        o = min(e, end) - max(s, start)
        if o > 0:
            overlap[spk] = overlap.get(spk, 0) + o
    return max(overlap, key=overlap.get) if overlap else None
