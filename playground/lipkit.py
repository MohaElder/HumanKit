"""Bake recorded speech to compact, audio-clocked 50 Hz HumanKit mouth tracks.

Uses separately installed Lumonopolis lipsync-2d offline ONNX weights.
Each frame contains percentages for open, round, spread, seal, bite and tip.
"""

import argparse
import json
from pathlib import Path
import subprocess
import numpy as np

LABELS = "sil PP FF TH DD kk CH SS nn RR aa E ih oh ou".split()
# Rest, bilabials, labiodentals, tongue contacts, fricatives, then vowels.
POSES = np.array(
    [
        [0, 0, 0, 0, 0, 0],
        [0, 0, 0, 1, 0, 0],
        [0.13, 0, 0.05, 0, 0.92, 0],
        [0.18, 0, 0.08, 0, 0, 0.88],
        [0.19, 0.02, 0.12, 0, 0, 0.70],
        [0.26, 0.05, 0.08, 0, 0, 0.15],
        [0.14, 0.40, 0.03, 0, 0, 0.18],
        [0.10, 0, 0.36, 0, 0, 0.16],
        [0.14, 0, 0.09, 0, 0, 0.58],
        [0.21, 0.39, 0.02, 0, 0, 0.13],
        [0.84, 0.03, 0.07, 0, 0, 0],
        [0.44, 0.01, 0.45, 0, 0, 0],
        [0.24, 0.01, 0.55, 0, 0, 0],
        [0.55, 0.68, 0.01, 0, 0, 0],
        [0.22, 0.89, 0, 0, 0, 0],
    ]
)


def features(samples):
    # 16 kHz causal STFT, Slaney bands and fixed normalization expected by the model.
    x = np.asarray(samples, np.float32)
    if x.ndim != 1 or not x.size or not np.all(np.isfinite(x)):
        raise ValueError("Expected nonempty mono audio")
    rms = np.sqrt(np.mean(x * x))
    if rms > 0.005:
        x = np.clip(x * min(10, 0.125 / rms), -1, 1)
    x = np.pad(x, (0, (-len(x)) % 320))
    level = np.sqrt(np.mean(x.reshape(-1, 320) ** 2, axis=1))
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (240, 0)), 400)[::160]
    power = np.abs(np.fft.rfft(frames * np.hanning(401)[:-1], 512)) ** 2
    step = np.log(6.4) / 27
    mel = np.linspace(64 * 0.015, 15 + np.log(7.8) / step, 82)
    edges = np.where(mel < 15, mel / 0.015, 1000 * np.exp((mel - 15) * step))
    ramp = (np.fft.rfftfreq(512, 1 / 16000)[:, None] - edges[:-1]) / np.diff(edges)
    bands = np.maximum(0, np.minimum(ramp[:, :-1], 1 - ramp[:, 1:])) * 2 / (edges[2:] - edges[:-2])
    return ((np.log(power @ bands + 1e-6) + 6) / 4).astype("f")[None], level


def smooth(x):
    q = np.clip(x, 0, 1)
    return q * q * (3 - 2 * q)


def articulate(logits, curves, level):
    if logits.shape != (len(level), 15) or curves.shape != (len(level), 3):
        raise ValueError("Expected 15 visemes and three curves at 50 Hz")
    p = np.exp(logits - logits.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    jaw, purse, closure = np.clip(curves, 0, 1).T
    gate = smooth((level - 0.0005) / 0.009)
    vowels = p[:, 10:].sum(axis=1)
    pose = p @ POSES
    pose[:, 0] *= 0.76 + 0.44 * jaw
    pose[:, 1] = np.maximum(pose[:, 1], 0.81 * smooth((purse - 0.19) / 0.62) * vowels)
    pose[:, 2] *= 1 - 0.83 * pose[:, 1]
    pose *= gate[:, None]
    # Use a longer window before rounding than for the plosive release.
    pad = np.pad(pose, ((2, 3), (0, 0)))
    blends = sum(w * pad[i : i + len(p)] for i, w in enumerate([0.03, 0.14, 0.38, 0.30, 0.12, 0.03]))
    seal = smooth((p[:, 1] + 0.14 * closure * (1 - p[:, 0]) - 0.25) / 0.52)
    speech = np.pad(gate, (4, 4))
    seal *= np.maximum.reduce([speech[i : i + len(p)] for i in range(9)])
    pad = np.pad(seal, (1, 2))
    lock = np.maximum.reduce([seal, pad[2:-1] * 0.91, pad[3:] * 0.36, pad[:-3] * 0.38])
    blends[:, 3] = lock
    blends[:, [0, 1, 2, 4, 5]] *= 1 - lock[:, None]
    return np.rint(100 * np.clip(blends, 0, 1)).astype(int)


def bake(session, audio):
    samples = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(audio),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "-",
            ]
        ),
        "<f4",
    )
    mel, level = features(samples)
    logits, curves = session.run(["viseme15_logits", "mouth_curves"], {"mel": mel})
    return articulate(logits[0], curves[0], level)


def load_model(path):
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("audio", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix != ".json" or args.output.resolve() == args.audio.resolve():
        parser.error("Choose a separate .json output")
    track = bake(load_model(args.model), args.audio)
    args.output.write_text(json.dumps(track.tolist(), separators=(",", ":")))
    print(args.output, len(track), "frames at 50 Hz")
