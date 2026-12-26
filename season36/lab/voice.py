"""Optional neural path. Imports model dependencies only when a model is used."""
from pathlib import Path
from time import perf_counter_ns, sleep
from audio_lab import RATE, HOP, THRESHOLD, blocks, rms, answer, phrases, save_wav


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


def elapsed(start):
    return round((perf_counter_ns()-start)/1e6, 3)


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


def measure(asr, tts, data, output, cache=None):
    """Paced fixture. A virtual output sink replaces the loudspeaker."""
    stream = asr.create_stream()
    frames = list(blocks(data))
    last = max(i for i,b in enumerate(frames) if rms(b) >= THRESHOLD)
    stop = last + 12
    if stop >= len(frames) or len(frames[stop]) != HOP*2:
        raise ValueError('Need 240 ms of trailing quiet')
    t0 = perf_counter_ns()
    marks = {}
    for i, frame in enumerate(frames[:stop+1]):
        sleep(max(0, ((i+1)*20-elapsed(t0))/1000))
        if i == last:
            marks['last_loud'] = elapsed(t0)
        if i == stop:
            marks['endpoint'] = elapsed(t0)
        feed(asr, stream, frame)
    final = feed(asr, stream, b'', finish=True)
    marks['final'] = elapsed(t0)
    words = phrases(answer(final))[0]
    marks['text'] = elapsed(t0)
    pcm = speak(tts, words) if cache is None else cache[words]
    marks['pcm_ready'] = elapsed(t0)
    buffer = bytearray()
    for i, packet in enumerate(blocks(pcm)):
        sleep(max(0, (marks['pcm_ready'] + i*20 - elapsed(t0))/1000))
        buffer.extend(packet)
        if i == 0:
            marks['first_write'] = elapsed(t0)
        if rms(packet) >= THRESHOLD:
            marks['first_loud_write'] = elapsed(t0)
            break
    else:
        raise ValueError('Silent answer')
    if output is not None:
        save_wav(output, pcm)
    return dict(ms=marks, final=final, first_phrase=words,
                input_last_loud_end_ms=(last+1)*20, output_leading_frames=i,
                tts_ms=round(marks['pcm_ready']-marks['text'], 3),
                wait_ms=round(marks['first_loud_write']-marks['last_loud'],3))
