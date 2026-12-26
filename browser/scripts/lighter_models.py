"""
Rewrite some models so that they need less memory and still give the same results.

The model that finds text needs 500 MB for an A4 page, nearly all of it in a few layers that run
at a half or a quarter of the page's resolution. Those layers only look at nearby pixels, so
running them on one horizontal strip of the page at a time, with some overlap, takes 240 MB.

The model that reads text returns a score for each of 18,710 characters at every position, up to
90 MB at a time, of which only the best one is used. The same goes for the model that finds the
staves, with 6 scores for every pixel.
"""

from collections.abc import Callable, Iterable

import numpy as np
import onnx
from onnx import helper, numpy_helper

STRIPS = 4
# RapidOCR scales pages to a multiple of 32 pixels, and the model halves them up to 5 times.
# Cutting at multiples of 32 keeps every layer aligned. Overlap: more than any layer looks around.
GRID = 32
OVERLAP = 32
END = np.iinfo(np.int64).max


def find_text_in_strips(model: onnx.ModelProto) -> None:
    """Made for PP-OCRv6 det: fails if the model is ever replaced by one with other layers."""
    graph = model.graph
    _skip_identities(graph)
    page, probabilities = graph.input[0].name, graph.output[0].name
    _take_page_as_bytes(graph)
    # First layers, from the page down to a quarter of its size
    run_in_strips(graph, {page: 1}, ("p2o.pd_op.relu.4.0", 4), overlap=OVERLAP)
    # Two blocks that treat every pixel on its own, so they need no overlap
    run_in_strips(graph, {"Mul.1": 4}, ("Add.23", 4))
    run_in_strips(graph, {"Add.25": 4}, ("Add.33", 4))
    # Last layers, back up to the full size
    _average_before_convolution(graph, "p2o.pd_op.conv2d.50.0", "p2o.pd_op.pool2d.4.0")
    run_in_strips(
        graph,
        {"Add.33": 4, "Add.181": 8},
        ("p2o.pd_op.conv2d.62.0", 4),
        overlap=OVERLAP,
        shared=("p2o.pd_op.hardsigmoid.8.0",),
    )
    run_in_strips(
        graph, {"Add.215": 4, "Add.207": 8, "Add.199": 16, "Add.191": 32}, (probabilities, 1), overlap=OVERLAP
    )


def return_best_characters(model: onnx.ModelProto) -> None:
    """Return [character, score] for every position; python/browser_entry.py reads them."""
    graph = model.graph
    scores = graph.output[0].name
    graph.node.extend(
        [
            helper.make_node("ArgMax", [scores], ["best/index"], axis=2, keepdims=1),
            helper.make_node("Cast", ["best/index"], ["best/character"], to=onnx.TensorProto.FLOAT),
            helper.make_node("ReduceMax", [scores], ["best/score"], axes=[2], keepdims=1),
            helper.make_node("Concat", ["best/character", "best/score"], ["best"], axis=2),
        ]
    )
    del graph.output[:]
    graph.output.append(helper.make_tensor_value_info("best", onnx.TensorProto.FLOAT, [None, None, 2]))


def return_kind_of_symbol(model: onnx.ModelProto) -> None:
    """Return what every pixel shows, 0 to 5; python/app/services/omr.py reads it."""
    graph = model.graph
    result = graph.output[0].name
    for node in graph.node:
        node.output[:] = ["scores" if name == result else name for name in node.output]
    graph.node.extend(
        [
            helper.make_node("ArgMax", ["scores"], ["best"], axis=1, keepdims=0),
            helper.make_node("Cast", ["best"], [result], to=onnx.TensorProto.UINT8),
        ]
    )
    del graph.output[:]
    graph.output.append(helper.make_tensor_value_info(result, onnx.TensorProto.UINT8, [None, None, None]))


def run_in_strips(
    graph: onnx.GraphProto,
    sources: dict[str, int],
    target: tuple[str, int],
    overlap: int = 0,
    shared: tuple[str, ...] = (),
) -> None:
    """
    Run the layers between `sources` and `target` once per strip and join the results.

    Tensors come with the number of page pixels that one of their rows stands for. Every strip
    gets the whole of the `shared` tensors.
    """
    result, result_scale = target
    inside = _nodes_between(graph, sources, result, shared)
    layers = [graph.node[i] for i in sorted(inside)]
    made_inside = {name for node in layers for name in node.output}
    for i, node in enumerate(graph.node):
        if i not in inside and (used := made_inside.intersection(node.input) - {result}):
            raise ValueError(f"{used} is needed outside the strips that end in {result}")

    nodes: list[onnx.NodeProto] = []
    numbers: dict[str, onnx.TensorProto] = {}

    def number(value: int) -> str:
        name = f"{result}/number_{value}"
        numbers[name] = numpy_helper.from_array(np.array([value], np.int64), name)
        return name

    def add(kind: str, *inputs: str, **attributes: int) -> str:
        name = f"{result}/{kind}_{len(nodes)}"
        nodes.append(helper.make_node(kind, list(inputs), [name], **attributes))
        return name

    # Everything below is in page pixels. The page size is only known when the model runs.
    source, scale = next(iter(sources.items()))
    height = add("Mul", add("Gather", add("Shape", source), number(2), axis=0), number(scale))
    units = add("Div", height, number(GRID))
    cuts = [number(0)]
    for k in range(1, STRIPS):
        cuts.append(add("Mul", add("Div", add("Mul", units, number(k)), number(STRIPS)), number(GRID)))

    parts = []
    for k, cut in enumerate(cuts):
        last = k == STRIPS - 1
        top = cut
        if overlap and k > 0:
            above = add("Sub", cut, number(overlap))
            top = add("Where", add("Less", above, number(0)), number(0), above)
        bottom = number(END) if last else add("Add", cuts[k + 1], number(overlap))

        names = {name: f"{result}/{k}/{name}" for name in made_inside}
        for source, scale in sources.items():
            first = add("Div", top, number(scale))
            end = number(END) if last else add("Div", bottom, number(scale))
            names[source] = add("Slice", source, first, end, number(2))
        nodes += [_copy(node, names, f"{result}/{k}/{node.name}") for node in layers]

        part = names[result]
        if overlap:
            first = add("Div", add("Sub", cut, top), number(result_scale))
            rows = None if last else add("Div", add("Sub", cuts[k + 1], cut), number(result_scale))
            part = add("Slice", part, first, number(END) if rows is None else add("Add", first, rows), number(2))
        parts.append(part)
    nodes.append(helper.make_node("Concat", parts, [result], axis=2))

    before = [node for i, node in enumerate(graph.node) if i < max(inside) and i not in inside]
    after = [node for i, node in enumerate(graph.node) if i > max(inside)]
    _replace_nodes(graph, [*before, *nodes, *after])
    graph.initializer.extend(numbers.values())


def _nodes_between(graph: onnx.GraphProto, sources: Iterable[str], result: str, shared: tuple[str, ...]) -> set[int]:
    maker = {name: i for i, node in enumerate(graph.node) for name in node.output}
    users: dict[str, list[int]] = {}
    for i, node in enumerate(graph.node):
        for name in node.input:
            users.setdefault(name, []).append(i)

    def follow(start: list[int], step: Callable[[onnx.NodeProto], list[int]]) -> set[int]:
        found: set[int] = set()
        while start:
            i = start.pop()
            if i not in found:
                found.add(i)
                start += step(graph.node[i])
        return found

    limits = {*sources, *shared}
    after = follow(
        [i for source in sources for i in users[source]],
        lambda node: [i for name in node.output if name not in shared for i in users.get(name, [])],
    )
    before = follow([maker[result]], lambda node: [maker[x] for x in node.input if x in maker and x not in limits])
    return after & before


def _take_page_as_bytes(graph: onnx.GraphProto) -> None:
    """
    Let the model turn pixels into the numbers it was trained on, instead of RapidOCR.

    As 4-byte numbers a page takes 33 MB, at once in Python, on its way here and in the model.
    There are only 256 different values, so a table gives exactly RapidOCR's result.
    """
    page = graph.input[0]
    page.type.tensor_type.elem_type = onnx.TensorProto.UINT8
    # DetPreProcess.normalize in RapidOCR, with the mean and std (both 0.5) of its configuration
    values = (np.arange(256).astype("float32") * (1 / 255.0) - np.array(0.5)) / np.array(0.5)
    graph.initializer.append(numpy_helper.from_array(values.astype(np.float32), "page/values"))
    for node in graph.node:
        node.input[:] = ["page/numbers" if name == page.name else name for name in node.input]
    graph.node.insert(0, helper.make_node("Cast", [page.name], ["page/pixels"], "page/cast", to=onnx.TensorProto.INT32))
    graph.node.insert(1, helper.make_node("Gather", ["page/values", "page/pixels"], ["page/numbers"], "page/look_up", axis=0))


def _skip_identities(graph: onnx.GraphProto) -> None:
    """The model names every result twice, through Identity nodes. Use the first name everywhere."""
    results = {output.name for output in graph.output}
    first_name: dict[str, str] = {}
    kept = []
    for node in graph.node:
        node.input[:] = [first_name.get(name, name) for name in node.input]
        if node.op_type == "Identity" and node.output[0] not in results:
            first_name[node.output[0]] = node.input[0]
        else:
            kept.append(node)
    _replace_nodes(graph, kept)


def _average_before_convolution(graph: onnx.GraphProto, convolution: str, average: str) -> None:
    """The average of a 1x1 convolution is the convolution of the average, which needs no page-sized result."""
    position, pool = next((i, node) for i, node in enumerate(graph.node) if average in node.output)
    layer = next(node for node in graph.node if convolution in node.output)
    kernel = next(attribute.ints for attribute in layer.attribute if attribute.name == "kernel_shape")
    if list(kernel) != [1, 1] or pool.op_type != "GlobalAveragePool" or list(pool.input) != [convolution]:
        raise ValueError(f"{average} is not the average of a 1x1 convolution")
    source, averaged = layer.input[0], f"{average}/source"
    pool.input[0], pool.output[0] = source, averaged
    graph.node.insert(position + 1, _copy(layer, {source: averaged, convolution: average}, f"{average}/convolution"))


def _copy(node: onnx.NodeProto, names: dict[str, str], new_name: str) -> onnx.NodeProto:
    copy = onnx.NodeProto()
    copy.CopyFrom(node)
    copy.name = new_name
    copy.input[:] = [names.get(name, name) for name in node.input]
    copy.output[:] = [names.get(name, name) for name in node.output]
    return copy


def _replace_nodes(graph: onnx.GraphProto, nodes: list[onnx.NodeProto]) -> None:
    copies = [_copy(node, {}, node.name) for node in nodes]
    del graph.node[:]
    graph.node.extend(copies)
