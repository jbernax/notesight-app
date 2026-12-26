"""
Stand-in for `onnxruntime` with the part of its API that homr and RapidOCR use.

Models run in a separate web worker (src/engine/models.worker.ts). Results stay there until
Python reads them, so the decoder's large caches are never copied back and forth.
"""

from __future__ import annotations

from pathlib import PurePath
from typing import Any

import notesight_host as host
import numpy as np
from pyodide.ffi import to_js

__version__ = "web"

_released: list[int] = []


class OrtValue:
    """A tensor that lives in the models worker, or a numpy array on its way there."""

    def __init__(self, tensor: int | None = None, array: np.ndarray | None = None) -> None:
        self._tensor = tensor
        self._array = array

    @staticmethod
    def ortvalue_from_numpy(array: np.ndarray, *_device: Any) -> OrtValue:
        return OrtValue(array=array)

    def numpy(self) -> np.ndarray:
        if self._array is None:
            reply = host.read(self._tensor)
            data = np.frombuffer(reply.data.to_bytes(), dtype=np.dtype(reply.dtype))
            self._array = data.reshape(tuple(reply.dims.to_py()))
        return self._array

    def _feed(self) -> Any:
        return self._tensor if self._tensor is not None else _to_host(self._array)

    def __del__(self) -> None:
        if self._tensor is not None:
            _released.append(self._tensor)


def _take_released() -> Any:
    """Tensors Python no longer uses; the models worker frees them with the next call."""
    released = to_js(_released)
    _released.clear()
    return released


def _to_host(array: Any) -> Any:
    array = np.asarray(array)
    data = np.ascontiguousarray(array).reshape(-1).view(np.uint8)
    return host.tensor(array.dtype.name, to_js(data), to_js(list(array.shape)))


class IOBinding:
    def __init__(self) -> None:
        self._inputs: dict[str, OrtValue] = {}
        self._outputs: list[str] = []
        self._results: list[OrtValue] = []

    def bind_cpu_input(self, name: str, array: np.ndarray) -> None:
        self._inputs[name] = OrtValue(array=array)

    def bind_ortvalue_input(self, name: str, value: OrtValue) -> None:
        self._inputs[name] = value

    def bind_output(self, name: str, *_device: Any) -> None:
        if name not in self._outputs:
            self._outputs.append(name)

    def get_outputs(self) -> list[OrtValue]:
        return self._results

    def copy_outputs_to_cpu(self) -> list[np.ndarray]:
        return [value.numpy() for value in self._results]


class _Named:
    def __init__(self, name: str) -> None:
        self.name = name


class _ModelMeta:
    def __init__(self, metadata: dict[str, str]) -> None:
        self.custom_metadata_map = metadata


class SessionOptions:
    pass


class GraphOptimizationLevel:
    ORT_ENABLE_ALL = 99


class InferenceSession:
    def __init__(self, path_or_bytes: Any, sess_options: Any = None, providers: Any = None, **_: Any) -> None:
        info = host.open(PurePath(str(path_or_bytes)).name, _take_released())
        self._session: int | None = info.session
        self._input_names = list(info.inputs.to_py())
        self._output_names = list(info.outputs.to_py())
        self._metadata = dict(info.metadata.to_py())

    def get_inputs(self) -> list[_Named]:
        return [_Named(name) for name in self._input_names]

    def get_outputs(self) -> list[_Named]:
        return [_Named(name) for name in self._output_names]

    def get_providers(self) -> list[str]:
        return get_available_providers()

    def get_modelmeta(self) -> _ModelMeta:
        return _ModelMeta(self._metadata)

    def io_binding(self) -> IOBinding:
        return IOBinding()

    def run(self, output_names: list[str] | None, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
        inputs = {name: OrtValue(array=array) for name, array in feeds.items()}
        return [value.numpy() for value in self._run(inputs, output_names or self._output_names)]

    def run_with_iobinding(self, iobinding: IOBinding, *_: Any) -> None:
        iobinding._results = self._run(iobinding._inputs, iobinding._outputs)

    def _run(self, inputs: dict[str, OrtValue], outputs: list[str]) -> list[OrtValue]:
        tensors = host.run(
            self._session,
            to_js(list(inputs)),
            to_js([value._feed() for value in inputs.values()]),
            to_js(outputs),
            _take_released(),
        )
        return [OrtValue(tensor=tensor) for tensor in tensors.to_py()]

    def __del__(self) -> None:
        # Frees the model's memory as soon as homr is done with it, which matters on phones
        if getattr(self, "_session", None) is not None:
            host.close(self._session)


def get_available_providers() -> list[str]:
    return ["CPUExecutionProvider"]


def get_device() -> str:
    return "CPU"


def set_default_logger_severity(_severity: int) -> None:
    pass


def preload_dlls(*_args: Any, **_kwargs: Any) -> None:
    pass
