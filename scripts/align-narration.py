"""Align paired narration WAV/TXT files to recognized words; output WAV-relative caption cues."""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np


def normalized(word):
    return re.sub(r"[^a-z0-9]", "", word.lower())


def align(script, recognized, duration):
    tokens = script.split()
    reference = [normalized(t) for t in tokens]
    heard = [normalized(w.word) for w in recognized]
    positions = {}
    matcher = difflib.SequenceMatcher(None, reference, heard, autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for i in range(size):
            positions[a + i] = (recognized[b + i].start, recognized[b + i].end)
    if not positions:
        raise ValueError('No recognized words match the script')
    # Interpolate missing script tokens only between matched anchors; retain the
    # supplied script verbatim and report the match rate for human review.
    missing = [i for i in range(len(tokens)) if i not in positions]
    for i in missing:
        before = max((j for j in positions if j < i), default=None)
        after = min((j for j in positions if j > i), default=None)
        # Use original matches, not previously interpolated values.
        matched = sorted(set(positions) - set(missing))
        before = max((j for j in matched if j < i), default=None)
        after = min((j for j in matched if j > i), default=None)
        lo = positions[before][1] if before is not None else 0.0
        hi = positions[after][0] if after is not None else duration
        lo = min(lo, hi)
        first = before + 1 if before is not None else 0
        last = after if after is not None else len(tokens)
        count = last - first
        positions[i] = (lo + (hi-lo)*(i-first)/count, lo + (hi-lo)*(i-first+1)/count)
    cues = []
    group = []
    for i, token in enumerate(tokens):
        if group and (len(' '.join(tokens[j] for j in group + [i])) > 45 or
                      positions[i][1] - positions[group[0]][0] > 5):
            cues.append([round(positions[group[0]][0], 3), round(positions[group[-1]][1], 3),
                         ' '.join(tokens[j] for j in group)])
            group = []
        group.append(i)
    if group:
        cues.append([round(positions[group[0]][0], 3), round(positions[group[-1]][1], 3),
                     ' '.join(tokens[j] for j in group)])
    return cues, (len(tokens)-len(missing))/len(tokens)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('directories', nargs='+', type=Path, help='Directories containing paired WAV and TXT files')
    parser.add_argument('--model', default='small.en')
    parser.add_argument('--device', choices=['cuda', 'cpu'], default='cuda')
    args = parser.parse_args()
    if os.name == 'nt':
        for folder in Path('tools/venv/Lib/site-packages/nvidia').glob('*/bin'):
            os.add_dll_directory(str(folder.resolve()))
            os.environ['PATH'] = str(folder.resolve()) + os.pathsep + os.environ['PATH']
    from faster_whisper import WhisperModel
    model = WhisperModel(args.model, device=args.device,
                         compute_type='int8_float16' if args.device == 'cuda' else 'int8',
                         cpu_threads=4, download_root='tools/models')
    ffmpeg = str(next(Path('tools/ffmpeg').rglob('ffmpeg.exe')).resolve())
    result = {}
    for directory in args.directories:
        for wav in sorted(directory.glob('*.wav')):
            txt = wav.with_suffix('.txt')
            if not txt.exists():
                continue
            with wave.open(str(wav), 'rb') as stream:
                duration = stream.getnframes() / stream.getframerate()
            raw = subprocess.check_output([ffmpeg, '-v', 'error', '-i', str(wav), '-ac', '1',
                                           '-ar', '16000', '-f', 's16le', '-'])
            audio = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768
            segments, _ = model.transcribe(audio, language='en', vad_filter=True,
                                          word_timestamps=True, beam_size=3)
            words = [w for seg in segments for w in (seg.words or [])]
            cues, rate = align(txt.read_text(encoding='utf-8').strip(), words, duration)
            result[wav.as_posix()] = cues
            print(f'{wav}: {rate:.0%} exact word matches; {len(cues)} cues', flush=True)
            if rate < .8:
                print(f'WARNING: low match rate for {wav}; review alignment', file=sys.stderr)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
