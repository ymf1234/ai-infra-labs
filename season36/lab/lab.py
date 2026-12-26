"""Read results, verify fixtures and replay a local, microphone-free voice desk."""
import argparse
import json
from pathlib import Path
from statistics import median
from audio_lab import (answer, blocks, digest, echo, ending, field, interrupt,
                       network_replay, noise, phrases, queue_gaps, read_wav,
                       revised, rms, save_wav, THRESHOLD)

BASE = Path(__file__).resolve().parent


def load(file):
    return json.loads(file.read_text(encoding='utf-8'))


def evaluate(levels):
    return dict(first_rms=levels[0], false_in_first_10=sum(v>=THRESHOLD for v in levels[:10]),
                loud_count=sum(v>=THRESHOLD for v in levels))


def decision(final, score, known):
    """Hypothetical classroom scores, not decoder confidence."""
    if not final:
        return '等终稿'
    return '复述' if score < 80 or not known else '只读查询'


def run(out=None, root=BASE):
    report = load(root/'capture.json')
    clips = {}
    for name, expected in report['sha256'].items():
        path = root/(name+'.wav')
        clips[name] = read_wav(path if path.exists() else BASE/(name+'.wav'))
        if digest(clips[name]) != expected:
            raise ValueError(name+' audio differs from capture')
    results = {}
    data = clips['court17']
    seq = report['sequence']
    frames = list(blocks(data))
    levels = [rms(p) for p in frames]
    results['701'] = dict(file='court17.wav', rate_hz=16000, channels=1, width_bytes=2,
                          samples=len(data)//2, data_bytes=len(data), duration_ms=len(data)/32)
    results['702'] = dict(block_count=len(frames), last_start_ms=(len(frames)-1)*20,
                          valid_last_samples=len(frames[-1])//2, rejoined=b''.join(frames)==data)
    results['703'] = dict(threshold=THRESHOLD, clean=evaluate(levels),
                          peak1200=evaluate([rms(p) for p in blocks(noise(data,1200))]))
    end_levels = [rms(p) for p in blocks(clips['switch']) if len(p)==640]
    results['704'] = dict(file='switch.wav', last_loud_end_ms=20*(1+max(
        i for i,l in enumerate(end_levels) if l>=THRESHOLD)),
        first_endpoint_ms={str(t):ending(end_levels,t) for t in (2,4,12)})
    results['705'], impaired = network_replay(data)
    streams = report['streams']
    results['706'] = dict(engine=report['sherpa'], expected=report['prompts']['court17'],
                          clean=streams['court17']['final'], repaired=report['impaired']['final'])
    results['707'] = streams['court17']
    results['708'] = {k:dict(text=v['final'],court=field(v['final']))
                      for k,v in streams.items() if k.startswith('court')}
    results['709'] = dict(streams['switch'],hour=revised(streams['switch']['final']),
                          incomplete=revised('晚上七点改成'))
    cases = [(False,96,True),(True,79,True),(True,80,True),(True,99,False)]
    results['710'] = dict(source='教学分数，非模型概率',
                          decisions=[[a,b,c,decision(a,b,c)] for a,b,c in cases])
    results['711'] = dict(sentences=phrases(answer(streams['court17']['final'])),
                          fallback=phrases(answer('我没听清')))
    times = report['timings']
    results['712'] = dict(native_hz=report['tts_native_hz'], output_hz=16000,
                          warm_first_sentence_ms=[r['tts_ms'] for r in times],
                          words=times[0]['first_phrase'])
    arrivals = [0,20,80,100,120]
    results['713'] = dict(arrivals_ms=arrivals, immediate=queue_gaps(arrivals,0),
                          prebuffer=queue_gaps(arrivals,40))
    req, resp = [clips[k] for k in seq], [clips[k+'-answer'] for k in seq]
    safe, track = interrupt(req,resp)
    unsafe, leaking = interrupt(req,resp,False)
    if safe != report['interrupt'] or read_wav(root/'corrected.wav') != track:
        raise ValueError('Recorded track does not match replay')
    results['714'] = dict(wait_after_request_start_ms=safe['stop_after_ms'],
                          start_after_answer_ms=400, flushed=safe['flushed'])
    results['715'] = dict(safe_late_drops=safe['late_drops'], safe_bad=safe['stale_writes'],
                          unguarded_bad=unsafe['stale_writes'])
    results['716'] = dict(stamps_ms=times[0]['ms'], last_loud_file_ms=times[0]['input_last_loud_end_ms'],
                          leading_frames=times[0]['output_leading_frames'])
    waits = []
    for i,row in enumerate(times,1):
        marks = row['ms']
        if list(marks.values()) != sorted(marks.values()):
            raise ValueError('Clock reversed')
        wait = round(marks['first_loud_write']-marks['last_loud'],3)
        if wait != row['wait_ms']:
            raise ValueError('Wrong latency boundary')
        speech = read_wav(root/f'run{i}.wav')
        first = next(j for j,p in enumerate(blocks(speech)) if rms(p)>=THRESHOLD)
        if first != row['output_leading_frames'] or digest(speech)!=report['timing_pcm'][i-1]:
            raise ValueError('Wrong first loud frame')
        waits.append(wait)
    cached = []
    for row in report['cached']:
        marks = row['ms']
        wait = round(marks['first_loud_write'] - marks['last_loud'],3)
        if (wait != row['wait_ms'] or row['first_phrase'] != times[0]['first_phrase']
                or row['output_leading_frames'] != times[0]['output_leading_frames']
                or list(marks.values()) != sorted(marks.values())):
            raise ValueError('Different cache contents or invalid timing')
        cached.append(wait)
    results['717'] = dict(wait_to_first_loud_write_ms=waits, median_ms=median(waits),
                          cached_wait_ms=cached, cached_median_ms=median(cached),
                          max_ms=max(waits), acoustic_measurement=False)
    results['718'] = echo(resp[0], req[1])
    rows = report['trials']
    results['719'] = dict(by_peak={str(p):sum(r['correct'] for r in rows if r['peak']==p)
                                   for p in (0,1200,6000)}, per_peak=4, trials=rows)
    slots = [field(streams[k]['final']) for k in seq]
    results['720'] = dict(sequence=seq,courts=slots,player=safe,unsafe_frames=len(unsafe['stale_writes']),
                          last_answer=answer(streams[seq[-1]]['final']),
                          accepted=(slots==[17,70,17,70] and not safe['stale_writes']
                                    and len(unsafe['stale_writes'])==safe['late_drops']==6
                                    and track.endswith(resp[-1])))
    noisy = next(r for r in rows if r['name']=='court70' and r['peak']==1200)
    results['720']['noisy_last_reply'] = answer(noisy['final'])
    if out is not None:
        out.mkdir(parents=True,exist_ok=False)
        for name, pcm in [('repaired',impaired),('protected',track),('unguarded',leaking),
                          ('noisy',noise(data,1200))]:
            save_wav(out/(name+'.wav'),pcm)
        (out/'replay.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='cmd', required=True)
    cmd.add_parser('show').add_argument('lesson',choices=[str(i) for i in range(701,721)])
    cmd.add_parser('check')
    replay = cmd.add_parser('replay')
    replay.add_argument('new_directory',type=Path)
    replay.add_argument('--capture',type=Path,default=BASE)
    args = parser.parse_args()
    if args.cmd == 'show':
        print(json.dumps(load(BASE/'results.json')[args.lesson], ensure_ascii=False,indent=2))
    elif args.cmd == 'check':
        current = run()
        if current != load(BASE/'results.json') or not current['720']['accepted']:
            raise SystemExit('FAILED: replay and reference disagree, or end-to-end example failed')
        second = load(BASE/'repeat.json')
        raw2 = load(BASE/'repeat-capture.json')
        if (not second['720']['accepted'] or len(second) != 20
                or second['719']['trials'] != raw2['trials']
                or second['717']['cached_wait_ms'] != [v['wait_ms'] for v in raw2['cached']]
                or second['717']['wait_to_first_loud_write_ms'] != [v['wait_ms'] for v in raw2['timings']]):
            raise SystemExit('FAILED: second run does not match its timing or trial records')
        print('PASS: 20 records, frozen model outputs, WAV checks and cancellation replay')
    else:
        result=run(args.new_directory,args.capture)
        print(json.dumps(result['720'],ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
