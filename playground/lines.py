"""Render the demo dialogue offline with Kokoro ONNX, no voice runtime on the site."""

import argparse
from pathlib import Path
import json
import subprocess
import lipkit

import numpy as np
import onnxruntime as ort

lines = {
    "pilot": (
        "am_michael",
        0.99,
        [
            "Im ɪlˈIəs. I jˈust tə flˈI plˈAnz. nˈW I mˈOstli wˈɔk.",
            "lɛts ɡɛt ə lˈɪɾəl klˈOsɚ. kæn ju sˈi ðə ɡɹˈA ɪn mI hˈɛɹ?",
        ],
    ),
    "botanist": (
        "af_heart",
        1.02,
        [
            "hˈA, Im mˈIə. wˈɛlkəm tə hjˈumən kˈɪt.",
            "I wˈɜɹk wɪð plˈænts. ðɪs ɹˈum kʊd jˈuz ə fjˈu.",
        ],
    ),
    "chef": (
        "am_fenrir",
        1.01,
        [
            "hˈI, Im kˈI. ˈɛniwʌn ˈɛls ɡˈɛɾɪŋ hˈʌŋɡɹi?",
            "I θˈɪŋk wiv wˈɔkt ɪnˈʌf. hˈW əbˈWt lˈʌnʧ?",
        ],
    ),
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("voices", type=Path)
parser.add_argument("dest", type=Path)
parser.add_argument("--lip-model", type=Path, help="Offline lipsync-2d ONNX model")
args = parser.parse_args()
root, dest = args.voices, args.dest
lip_model = lipkit.load_model(args.lip_model) if args.lip_model else None
session = ort.InferenceSession(str(root / "model_quantized.onnx"), providers=["CPUExecutionProvider"])
vocab = json.loads((root / "tokenizer.json").read_text())["model"]["vocab"]
for person, (voice, speed, texts) in lines.items():
    table = np.fromfile(root / (voice + ".bin"), "f").reshape(-1, 256)
    for number, text in enumerate(texts):
        tokens = [vocab[c] for c in text]
        audio = session.run(
            None,
            {
                "input_ids": np.array([[0, *tokens, 0]], np.int64),
                "style": table[[len(tokens) - 1]],
                "speed": np.array([speed], "f"),
            },
        )[0].ravel()
        audio *= 0.92 / max(0.2, np.max(np.abs(audio)))
        base = dest / person / ("line" + str(number))
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "f32le",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-i",
                "-",
                "-b:a",
                "96k",
                str(base.with_suffix(".mp3")),
            ],
            input=audio.tobytes(),
            check=True,
        )
        if lip_model is not None:
            track = lipkit.bake(lip_model, base.with_suffix(".mp3"))
            base.with_suffix(".json").write_text(json.dumps(track.tolist(), separators=(",", ":")))
            print(person, number, len(track), "LipKit frames")
            continue
        # Lightweight fallback for installations without the optional model.
        windows = np.pad(audio, (0, -len(audio) % 480)).reshape(-1, 480)
        rms = np.sqrt((windows**2).mean(axis=1))
        energy = np.clip((rms / np.percentile(rms, 94)) ** 0.68 - 0.045, 0, 1)
        spec = np.abs(np.fft.rfft(windows * np.hanning(480))) ** 2
        low = spec[:, 5:13].sum(axis=1)
        high = spec[:, 13:40].sum(axis=1)
        ratio = low / (low + high + 1e-5)
        envelope = np.stack(
            [energy * (0.95 - 0.38 * ratio), energy * ratio**3 * 0.69, energy * (1 - ratio) * 0.4],
            axis=1,
        )
        base.with_suffix(".json").write_text(json.dumps(np.rint(envelope * 100).astype(int).tolist()))
        print(person, number, round(len(audio) / 24000, 2))
