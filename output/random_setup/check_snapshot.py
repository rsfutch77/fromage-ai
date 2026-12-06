"""Compare a replayed snapshot with a training run's checkpoint, array by array.

Usage: python output/random_setup/check_snapshot.py SNAPSHOT CHECKPOINT
"""
import sys

import numpy as np

with np.load(sys.argv[1]) as a, np.load(sys.argv[2]) as b:
    for key in ("weights", "bias"):
        same = np.array_equal(a[key], b[key])
        print(f"{key}: {'identical' if same else 'DIFFERENT'}")
