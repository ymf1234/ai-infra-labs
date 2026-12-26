"""Generate synthetic questions or re-run neural experiments in an empty directory."""
from pathlib import Path
from prepare import ready
import argparse
import json
import platform
from audio_lab import (digest, field, read_wav, save_wav, noise, answer,
                       interrupt, network_replay, revised)
from voice import recognizer, synthesizer, listen, speak, measure

BASE = Path(__file__).resolve().parent
TEXT = {
    'court17':'请问十七号场地在哪里？',
    'court70':'请问七十号场地在哪里？',
    'date17':'我要预约六月十七号。',
    'date27':'我要预约六月二十七号。',
    'switch':'晚上七点，改成八点。',
    'hours':'请问周末几点关门？',
}
EXPECTED = {'court17':17, 'court70':70, 'date17':17, 'date27':27}
SEQUENCE = ['court17','court70','court17','court70']


def create(tts, out):
    for name,text in TEXT.items():
        data = bytes(200*32) + speak(tts, text)
        if len(data) > 3610*32:
            raise ValueError(f'{name} too long for fixture')
        save_wav(out/(name+'.wav'), data.ljust(4010*32, b'\0'))


def cached_runs(asr, data, report, out):
    words = report['timings'][0]['first_phrase']
    cache = {words:read_wav(out/'run1.wav')}
    report['cached'] = [measure(asr,None,data,None,cache) for _ in range(3)]


def capture(root, source, out):
    import sherpa_onnx
    import numpy
    tts = synthesizer(root)
    if source is None:
        create(tts, out)
        source = out
    asr = recognizer(root)
    pcm = {name:read_wav(source/(name+'.wav')) for name in TEXT}
    report = dict(python=platform.python_version(), platform=platform.system(),
                  architecture=platform.machine(), sherpa=sherpa_onnx.__version__,
                  numpy=numpy.__version__, tts_native_hz=tts.sample_rate,
                  prompts=TEXT, sha256={k:digest(d) for k,d in pcm.items()})
    streams = report['streams'] = {k:listen(asr,d) for k,d in pcm.items()}
    print(json.dumps(streams, ensure_ascii=False), flush=True)
    report['impaired'] = listen(asr, network_replay(pcm['court17'])[1])
    report['hour'] = revised(streams['switch']['final'])
    rows = []
    for level in [0, 1200, 6000]:
        for name,target in EXPECTED.items():
            kind = 'court' if name.startswith('court') else 'date'
            text = listen(asr,noise(pcm[name],level))['final']
            actual = field(text,kind)
            rows.append(dict(name=name,peak=level,expected=target,final=text,
                             observed=actual,correct=(actual==target)))
    report['trials'] = rows
    report['sequence'] = SEQUENCE
    responses = {}
    for name in dict.fromkeys(SEQUENCE):
        response = answer(streams[name]['final'])
        data = responses[name] = speak(tts, response)
        save_wav(out/(name+'-answer.wav'), data)
        report['sha256'][name+'-answer'] = digest(data)
    req, resp = [pcm[k] for k in SEQUENCE], [responses[k] for k in SEQUENCE]
    report['interrupt'], track = interrupt(req, resp)
    save_wav(out/'corrected.wav', track)
    report['timings'] = [measure(asr,tts,pcm['court17'],out/f'run{i}.wav')
                         for i in range(1,4)]
    report['timing_pcm'] = [digest(read_wav(out/f'run{i}.wav')) for i in range(1,4)]
    cached_runs(asr,pcm['court17'],report,out)
    print(json.dumps(report['timings'], ensure_ascii=False))
    (out/'capture.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('models',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--new-input',action='store_true')
    args = parser.parse_args()
    ready(args.models)
    args.out.mkdir(parents=True,exist_ok=False)
    capture(args.models, None if args.new_input else BASE, args.out)
