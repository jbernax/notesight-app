"""
Prepare the ONNX models for download: pack_models.py <originals> <output> [--full]

Weights are stored in a compact form and expanded again when the model loads, so the maths
stays in 32-bit floats. The music models take 8-bit weights (a quarter of the size); the text
models lose word spacing that way, so they use 16-bit floats (half the size). Some models are also
rewritten to need less memory (see lighter_models.py). The metadata is written next to each model
because the browser runtime cannot read it.
"""

from collections.abc import Callable
import json
from pathlib import Path
import sys

import numpy as np
import onnx
from onnx import helper, numpy_helper

from lighter_models import find_text_in_strips, return_best_characters, return_kind_of_symbol

MIN_WEIGHTS = 4096
LIGHTER = {
    "PP-OCRv6_det_small": find_text_in_strips,
    "PP-OCRv6_rec_small": return_best_characters,
    "segnet_308": return_kind_of_symbol,
}
Store = Callable[[str, np.ndarray], tuple[list[onnx.TensorProto], onnx.NodeProto]]


def store_int8(name: str, weights: np.ndarray) -> tuple[list[onnx.TensorProto], onnx.NodeProto]:
    # One scale per output channel: last axis of a matrix, first axis of a convolution
    axis = 1 if weights.ndim == 2 else 0
    others = tuple(i for i in range(weights.ndim) if i != axis)
    scale = np.maximum(np.abs(weights).max(axis=others), 1e-12) / 127
    packed = np.round(weights / np.expand_dims(scale, others)).astype(np.int8)
    names = [f"{name}_{part}" for part in ("packed", "scale", "zero")]
    arrays = (packed, scale.astype(np.float32), np.zeros(len(scale), np.int8))
    tensors = [numpy_helper.from_array(array, part) for part, array in zip(names, arrays)]
    return tensors, helper.make_node("DequantizeLinear", names, [name], axis=axis)


def store_float16(name: str, weights: np.ndarray) -> tuple[list[onnx.TensorProto], onnx.NodeProto]:
    packed = numpy_helper.from_array(weights.astype(np.float16), f"{name}_packed")
    return [packed], helper.make_node("Cast", [packed.name], [name], to=onnx.TensorProto.FLOAT)


def pack_weights(model: onnx.ModelProto, store: Store) -> None:
    graph = model.graph
    kept, expand = [], []
    for tensor in graph.initializer:
        weights = numpy_helper.to_array(tensor)
        if weights.dtype != np.float32 or weights.size < MIN_WEIGHTS or weights.ndim < 2:
            kept.append(tensor)
            continue
        tensors, node = store(tensor.name, weights)
        kept += tensors
        expand.append(node)
    nodes = expand + list(graph.node)
    del graph.initializer[:], graph.node[:]
    graph.initializer.extend(kept)
    graph.node.extend(nodes)


def main() -> None:
    originals, output = Path(sys.argv[1]), Path(sys.argv[2])
    for path in sorted(originals.glob("*.onnx")):
        target = output / path.name
        if target.exists():
            continue
        model = onnx.load(path)
        metadata = {prop.key: prop.value for prop in model.metadata_props}
        if "--full" not in sys.argv:
            pack_weights(model, store_float16 if "ocr" in path.name.lower() else store_int8)
        for name, make_lighter in LIGHTER.items():
            if path.name.startswith(name):
                make_lighter(model)
        onnx.checker.check_model(model)
        # ONNX Runtime refuses these, the checker doesn't
        names = [node.name for node in model.graph.node if node.name]
        if len(names) != len(set(names)):
            raise ValueError(f"{path.name}: several nodes have the same name")
        target.with_suffix(".json").write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
        onnx.save(model, target)
        print(f"  {path.stem[:28]}: {path.stat().st_size / 1e6:.1f} -> {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
