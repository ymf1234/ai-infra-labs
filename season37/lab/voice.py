"""第 36 季中本次使用的语音接口。"""
import wave
from pathlib import Path

RATE = 16000
HOP = 320                   # 20 ms
WIDTH = 2
THRESHOLD = 350


def read_wav(path):
    with wave.open(str(path), 'rb') as stream:
        if stream.getparams()[:3] != (1, WIDTH, RATE):
            raise ValueError("Expected 16000 Hz mono PCM16")
        count = stream.getnframes()
        data = stream.readframes(count)
        if count == 0 or len(data) != count * WIDTH:
            raise ValueError("Empty or truncated recording")
        return data


def save_wav(path, data):
    if not data or len(data) % WIDTH:
        raise ValueError("Expected whole samples")
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1, WIDTH, RATE, 0, 'NONE', 'not compressed'))
        stream.writeframes(data)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def blocks(data):
    if len(data) % WIDTH:
        raise ValueError("Half a sample")
    for offset in range(0, len(data), HOP * WIDTH):
        yield data[offset:offset + HOP * WIDTH]


def recognizer(root):
    import sherpa_onnx as so
    root = Path(root)/'asr'
    return so.OnlineRecognizer.from_zipformer2_ctc(
        model=str(root/'model.int8.onnx'), tokens=str(root/'tokens.txt'),
        num_threads=1, sample_rate=RATE, feature_dim=80, provider='cpu')


def synthesizer(root):
    import sherpa_onnx as so
    root = Path(root)/'tts'
    vits = so.OfflineTtsVitsModelConfig(
        model=str(root/'model.int8.onnx'), tokens=str(root/'tokens.txt'),
        lexicon=str(root/'lexicon.txt'))
    model = so.OfflineTtsModelConfig(vits=vits, num_threads=1, provider='cpu')
    config = so.OfflineTtsConfig(model=model)
    if not config.validate():
        raise ValueError('Invalid TTS files')
    return so.OfflineTts(config)


def speak(tts, text):
    """Return mono 16 kHz PCM16 bytes, filtered before downsampling."""
    import numpy as np
    result = tts.generate(text, sid=0, speed=1.0)
    x = np.asarray(result.samples, dtype=np.float64)
    if not len(x):
        raise ValueError("Empty TTS")
    if result.sample_rate != RATE:
        n = np.arange(-50,51)
        filt = np.sinc(n*14600/result.sample_rate) * np.hamming(len(n))
        x = np.convolve(x, filt/filt.sum(), mode='same')
        t = np.arange(0, len(x), result.sample_rate/RATE)
        x = np.interp(t, np.arange(len(x)), x)
    return np.rint(np.clip(x, -1, 1)*32767).astype('<i2').tobytes()


def feed(asr, stream, packet, finish=False):
    import numpy as np
    stream.accept_waveform(RATE, np.frombuffer(packet, '<i2').astype('float32')/32768)
    if finish:
        # Algorithmic padding only. Do not charge this as captured microphone time.
        stream.accept_waveform(RATE, np.zeros(8000, dtype='float32'))
        stream.input_finished()
    while asr.is_ready(stream):
        asr.decode_stream(stream)
    return asr.get_result(stream)


def listen(asr, data):
    """Feed one block at a time, unpaced. Events are stamped by input position."""
    stream = asr.create_stream()
    events, previous, end = [], '', 0
    for frame in blocks(data):
        end += len(frame)
        partial = feed(asr, stream, frame)
        if partial != previous:
            events.append([end/32, partial])
            previous = partial
    final = feed(asr, stream, b'', finish=True)
    return dict(partials=events, final=final)


