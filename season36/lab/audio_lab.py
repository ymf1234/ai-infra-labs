"""Offline replay primitives. A buffer of bytes is always mono signed LE PCM16."""
from collections import deque
import hashlib
from math import isqrt
import random
import re
import struct
import wave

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


def samples(data):
    return (value for value, in struct.iter_unpack('<h', data))


def rms(data):
    return isqrt(sum(x*x for x in samples(data)) // (len(data)//WIDTH))


def noise(data, peak, seed=36):
    if not peak:
        return data
    rng = random.Random(seed)
    values = (max(-32768, min(32767, v + rng.randint(-peak, peak)))
              for v in samples(data))
    return struct.pack('<%dh' % (len(data)//WIDTH), *values)


def onset(data, run=3, threshold=THRESHOLD):
    count = 0
    for i, block in enumerate(blocks(data)):
        count = count + 1 if rms(block) >= threshold else 0
        if count == run:
            return (i+1)*20
    return None


def ending(levels, tail):
    """Count complete 20 ms intervals. Return exclusive end, in ms."""
    if tail <= 0:
        raise ValueError("Need a positive hangover")
    active, quiet = False, 0
    for i, level in enumerate(levels):
        if level >= THRESHOLD:
            active, quiet = True, 0
        elif active:
            quiet += 1
            if quiet == tail:
                return (i+1)*20
    return None


def network_replay(data):
    packets = list(blocks(data))
    loudest = max(range(3, len(packets)-1), key=lambda i:rms(packets[i]))
    start = loudest - 3
    order = [*range(start), start, start+2, start+1, start+2, start+4,
             *range(start+5, len(packets))]
    delivered = {i: packets[i] for i in order}
    raw = b''.join(packets[i] for i in order)
    repaired = b''.join(delivered.get(i, bytes(len(p))) for i, p in enumerate(packets))
    return (dict(arrival=order[start:start+5], missing=sorted(set(range(len(packets)))-delivered.keys()),
                 duplicated=len(order)-len(delivered), repaired_ms=len(repaired)//32,
                 raw_bytes=len(raw), repaired_bytes=len(repaired),
                 repaired_matches_source=repaired == data), repaired)


def queue_gaps(arrivals, preroll):
    """One packet per 20 ms. Late packets delay the rest. No discard."""
    clock = preroll
    gaps = []
    for time_ms in arrivals:
        gaps.append(max(0, time_ms-clock))
        clock = max(time_ms, clock) + 20
    return dict(start_ms=preroll, starvation_ms=sum(gaps), gaps=gaps, end_ms=clock)


def field(text, kind='court'):
    """Small, conservative vocabulary. Never infer digits that are missing."""
    values = {'court': {'十七':17, '七十':70, '17':17, '70':70},
              'date': {'十七':17, '二十七':27, '17':17, '27':27},
              'hour': {'七':7, '八':8, '九':9, '7':7, '8':8, '9':9}}
    marker = dict(court='号', date='号日', hour='点')[kind]
    matches = re.findall(r'([零〇一二三四五六七八九十百千万两0-9]+)['+marker+']', text)
    if len(matches) != 1:
        return None
    return values[kind].get(matches[0])


def revised(text):
    """Only the explicit marker 改成 supersedes a previous value."""
    return field(text.rsplit('改成',1)[-1], 'hour')


def answer(text):
    n = field(text)
    if n == 17:
        return '十七号场地在一楼。请从东门进入。'
    if n == 70:
        return '七十号场地在二楼。请从西门进入。'
    return '请再说一遍场地号码。'


def phrases(text):
    return re.findall(r'[^。！？]+[。！？]?', text)


class Player:
    """Single writer. Check generation on arrival and just before writing PCM."""
    def __init__(self, protect=True):
        self.turn, self.protect = 0, protect
        self.queue, self.track, self.writes = deque(), bytearray(), []
        self.dropped, self.flushed = 0, 0

    def begin(self):
        self.turn += 1
        self.flushed += len(self.queue)
        self.queue.clear()
        return self.turn

    def offer(self, owner, packet):
        if self.protect and owner != self.turn:
            self.dropped += 1
            return
        self.queue.append((owner, packet))

    def tick(self):
        while self.queue:
            owner, packet = self.queue.popleft()
            if self.protect and owner != self.turn:
                self.dropped += 1
                continue
            self.track.extend(packet)
            self.writes.append((self.turn, owner))
            return


def interrupt(requests, responses, protect=True):
    """Play 400 ms before each new customer starts. Fast-forward quiet waits."""
    if len(requests) != len(responses) or len(requests) < 2:
        raise ValueError("Need one answer per request and a correction")
    player = Player(protect)
    owner = player.begin()
    lag, late = [], []
    for turn, response in enumerate(responses):
        packets = list(blocks(response))
        if turn:
            for packet in late:
                player.offer(owner-1, packet)
        for block in packets:
            player.offer(owner, block)
        if turn == len(responses)-1:
            while player.queue:
                player.tick()
            break
        stop = onset(requests[turn+1])
        if stop is None:
            raise ValueError("No subsequent speech detected")
        lag.append(stop)
        spent = 20 + stop//20
        if len(packets) <= spent+2:
            raise ValueError("The interruption must overlap the answer")
        for _ in range(spent):
            player.tick()
        # Hold back two following packets to simulate a callback already in flight.
        late = [player.queue.popleft()[1] for _ in range(2)]
        owner = player.begin()
    stale = [[i, t, src] for i,(t,src) in enumerate(player.writes) if t != src]
    return dict(stop_after_ms=lag, turns=player.turn, flushed=player.flushed,
                late_drops=player.dropped, stale_writes=stale,
                played_frames=len(player.writes), pcm_digest=digest(player.track)), bytes(player.track)


def echo(response, request, delay=4):
    def pack(values):
        return b''.join(struct.pack('<h', max(-32768,min(32767,x))) for x in values)
    # Known exact gain and delay. A one-block alignment error is the counterexample.
    reflection = bytes(delay*HOP*WIDTH) + pack(x//2 for x in samples(response))
    summed = pack(a+b for a,b in zip(samples(reflection),samples(request)))
    residual = pack(a-b for a,b in zip(samples(summed),samples(reflection)))
    wrong = pack(a-b for a,b in zip(samples(reflection),samples(bytes(HOP*WIDTH)+reflection)))
    exact = pack(a-b for a,b in zip(samples(reflection),samples(reflection)))
    return dict(delay_ms=20*delay, echo_trigger_ms=onset(reflection),
                aligned_ms=onset(exact), off_by_one_ms=onset(wrong),
                overlap_after_subtraction_ms=onset(residual))
