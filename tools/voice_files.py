#!/usr/bin/env python3
"""Make the files of the voice filter in ui/dist/voice from their originals.

    voice_files.py MODEL.onnx ort-wasm-simd-threaded.wasm

MODEL: 3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx, from the release `speaker-recongition-models` of
k2-fsa/sherpa-onnx. The other one: from the npm package onnxruntime-web 1.22.0. Needs `pip install onnx numpy`.

Kiro Crew gives out an app's files only with certain endings and up to 8 MiB each. So the weights become 8-bit numbers,
which the runtime turns back into full ones when it opens the model, and both files become compressed text in parts.
"""

import base64
import gzip
import hashlib
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "ui/dist/voice"
PART = 6_000_000        # characters
ORIGINALS = {
    "model": "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b",
    "runtime": "71aef04959c5c1b6de461b6538e2058e306610034a85aad2742d0c7fd4533fe4",
}


def smaller(data: bytes) -> bytes:
    """Only the big tables with two or more sides: single rows, such as variances, are too uneven for one scale."""
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper

    model = onnx.load_from_string(data)
    graph, nodes = model.graph, []
    for tensor in [t for t in graph.initializer if t.data_type == 1 and len(t.dims) > 1 and np.prod(t.dims) >= 256]:
        table = numpy_helper.to_array(tensor)
        scale = np.maximum(np.abs(table.reshape(table.shape[0], -1)).max(1) / 127, 1e-12).astype("f")
        small = np.clip(np.round(table / scale.reshape((-1,) + (1,) * (table.ndim - 1))), -127, 127).astype("i1")
        name = tensor.name
        graph.initializer.remove(tensor)
        graph.initializer.extend([numpy_helper.from_array(small, name + "_q"), numpy_helper.from_array(scale, name + "_s")])
        nodes.append(helper.make_node("DequantizeLinear", [name + "_q", name + "_s"], [name], axis=0))
    rest = list(graph.node)
    del graph.node[:]
    graph.node.extend(nodes + rest)
    return model.SerializeToString()


def write(name: str, data: bytes) -> None:
    text = base64.b64encode(gzip.compress(data, 9, mtime=0)).decode()
    pieces = [text[i:i + PART] for i in range(0, len(text), PART)]
    for old in OUT.glob(f"{name}-*.json"):
        old.unlink()
    for i, piece in enumerate(pieces, 1):
        about = {"file": name, "part": i, "parts": len(pieces), "bytes": len(data), "data": piece}
        (OUT / f"{name}-{i}.json").write_text(json.dumps(about, separators=(",", ":")) + "\n", encoding="ascii")
        print(f"{name}-{i}.json  {len(piece) / 1e6:.1f} MB")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    for name, path in zip(ORIGINALS, argv, strict=True):
        data = Path(path).read_bytes()
        if (found := hashlib.sha256(data).hexdigest()) != ORIGINALS[name]:
            print(f"{path} is not the expected {name}: its sum is {found}", file=sys.stderr)
            return 1
        write(name, smaller(data) if name == "model" else data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
