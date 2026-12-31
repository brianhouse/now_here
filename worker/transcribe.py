import io
from functools import cache
from itertools import groupby

import av
import mlx.core as mx
import numpy as np
from mlx_audio.stt import load as load_transcriber
from mlx_audio.vad import load as load_diarizer

TRANSCRIBER = 'CohereLabs/cohere-transcribe-2.0'
DIARIZER = 'mlx-community/Nemotron-3-Diarization'
MODEL = f'{TRANSCRIBER} + {DIARIZER}'
LANGUAGE = 'en'
RATE = 16000


def wants(entry, attachment):
    return attachment['kind'] == 'audio' and entry['type'] != 'music'


@cache
def models():
    return load_transcriber(TRANSCRIBER), load_diarizer(DIARIZER)


def decode(data):
    with av.open(io.BytesIO(data)) as source:
        # .qta memos also hold a spatial track that can't be decoded
        track = next(s for s in source.streams.audio if s.codec_context)
        resampler = av.AudioResampler('s16', 'mono', RATE)
        parts = [part.to_ndarray()[0]
                 for frame in [*source.decode(track), None]
                 for part in resampler.resample(frame)]
    return np.concatenate(parts).astype(np.float32) / 32768


def paragraphs(result, activity):
    def speaker(word):
        first = int(word['start'] * 100)
        rows = activity[first:max(int(word['end'] * 100), first + 1)]
        return f'S{rows.mean(axis=0).argmax().item() + 1:02}'

    for block in result.segments:
        for name, words in groupby(block['words'], speaker):
            words = list(words)
            yield {'start': words[0]['start'], 'end': words[-1]['end'],
                   'speaker': name,
                   'text': ' '.join(word['word'] for word in words)}
    if result.unaligned_words:
        end = result.segments[-1]['end']
        yield {'start': end, 'end': end, 'speaker': None,
               'text': ' '.join(w['text'] for w in result.unaligned_words)}


def join(segments):
    several = len({s['speaker'] for s in segments if s['speaker']}) > 1
    return '\n\n'.join(
        f"{s['speaker']}: {s['text']}" if several and s['speaker']
        else s['text'] for s in segments)


def read(data):
    transcriber, diarizer = models()
    audio = decode(data)
    result = transcriber.generate(audio, language=LANGUAGE,
                                  word_timestamps=True)
    # one row for each 10 ms, one column for each speaker
    activity = diarizer.generate(audio, RATE).speaker_probs
    segments = list(paragraphs(result, activity))
    mx.clear_cache()
    return {'kind': 'transcript', 'text': join(segments),
            'segments': segments}
