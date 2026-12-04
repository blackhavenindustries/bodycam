#!/usr/bin/env python3
"""Compare sampled-frame boxes; results are candidates, never privacy clearance."""
import argparse
import csv
from collections import defaultdict


def read(path):
    groups = defaultdict(list)
    with open(path, newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            key = (row['frame_id'], row['category'])
            box = tuple(float(row[k]) for k in ('x', 'y', 'width', 'height'))
            if not all(__import__('math').isfinite(v) for v in box) or box[2] <= 0 or box[3] <= 0:
                raise ValueError(f'invalid box in {path}: {row}')
            groups[key].append(box)
    return groups


def iou(a, b):
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    intersection = x * y
    return intersection / (a[2] * a[3] + b[2] * b[3] - intersection)


def score(refs, candidates, threshold):
    # Maximum-cardinality one-to-one matching, so duplicate flags remain false flags.
    matches = {}
    def assign(i, seen):
        for j, candidate in enumerate(candidates):
            if j in seen or iou(refs[i], candidate) < threshold:
                continue
            seen.add(j)
            if j not in matches or assign(matches[j], seen):
                matches[j] = i
                return True
        return False
    for i in range(len(refs)):
        assign(i, set())
    return len(matches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference')
    parser.add_argument('candidates')
    parser.add_argument('--iou', type=float, default=0.5)
    args = parser.parse_args()
    if not 0 < args.iou <= 1:
        parser.error('--iou must be greater than 0 and at most 1')
    refs, candidates = read(args.reference), read(args.candidates)
    totals = defaultdict(lambda: [0, 0, 0])
    for key in refs.keys() | candidates.keys():
        r, c = refs[key], candidates[key]
        matched = score(r, c, args.iou)
        t = totals[key[1]]
        t[0] += matched
        t[1] += len(r) - matched
        t[2] += len(c) - matched
    print('category,matched,missed,false_flags,recall,precision')
    for category, (matched, missed, false) in sorted(totals.items()):
        recall = f'{matched / (matched + missed):.3f}' if matched + missed else 'n/a'
        precision = f'{matched / (matched + false):.3f}' if matched + false else 'n/a'
        print(f'{category},{matched},{missed},{false},{recall},{precision}')


if __name__ == '__main__':
    main()
