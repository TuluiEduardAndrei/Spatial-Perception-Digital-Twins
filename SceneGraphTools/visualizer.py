"""Run in PyCharm to export one PNG per graph from the newest Desktop/Graphs JSONL."""
import argparse
import json
from collections import Counter
from pathlib import Path

import networkx as nx
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

# Enum order from Unity's SemanticSceneGraph.cs
RELATIONS = {
    "spatial": ("near", "far from", "higher than", "lower than", "above", "left of", "right of"),
    "support": ("supports", "standing on"),
    "comparative": ("same class as", "similar color as", "darker than", "lighter than",
                    "bigger than", "smaller than"),
}


def latest_jsonl():
    desktop = Path.home() / "Desktop"
    for folder in (desktop / "Graphs", desktop / "Graph"):
        files = list(folder.glob("*.jsonl"))
        if files:
            return max(files, key=lambda path: path.stat().st_mtime_ns)
    raise FileNotFoundError("No .jsonl file in Desktop/Graphs or Desktop/Graph")


def build_graph(snapshot):
    graph = nx.DiGraph()
    counts = Counter(node["className"] for node in snapshot["nodes"])

    for node in snapshot["nodes"]:
        name = node["className"]
        label = name if counts[name] == 1 else node["objectId"]
        rgb = tuple(max(0, min(1, node["color"][key])) for key in "rgb")
        graph.add_node(node["objectId"], label=label, color=rgb)

    for edge in snapshot["edges"]:
        source, target = edge["sourceId"], edge["targetId"]
        if source not in graph or target not in graph:
            raise ValueError(f"Unknown node in edge {source} -> {target}")

        # Each direction has its own arrow with all its relations, one per row.
        labels = []
        for field, names in RELATIONS.items():
            for value in edge.get(field) or []:
                labels.append(names[value] if isinstance(value, int) else value.lower().replace("_", " "))
        if graph.has_edge(source, target):
            graph[source][target]["labels"].extend(labels)
        else:
            graph.add_edge(source, target, labels=labels)
    return graph


def save_graph(graph, path):
    n = max(1, len(graph))
    # Work in points so that node boxes and text stay proportional as the graph grows.
    radius = max(180, 37 * n ** 1.55)
    positions = nx.circular_layout(graph, scale=radius)
    side = 2 * (radius + 95) / 72
    fig = Figure(figsize=(side, side), dpi=min(180, 6000 / side))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(-radius - 95, radius + 95)
    ax.set_ylim(-radius - 95, radius + 95)
    ax.set_axis_off()

    boxes = {}
    for key, (x, y) in positions.items():
        name = graph.nodes[key]["label"]
        r, g, b = graph.nodes[key]["color"]
        text_color = "white" if .299 * r + .587 * g + .114 * b < .5 else "black"
        width = max(84, 10 * len(name) + 22)
        boxes[key] = FancyBboxPatch(
            (x - width / 2, y - 21), width, 42, boxstyle="round,pad=0,rounding_size=7",
            facecolor=(r, g, b), edgecolor="#555555", zorder=3,
        )
        ax.add_patch(boxes[key])
        ax.text(x, y, name, ha="center", va="center", color=text_color,
                fontsize=14, fontweight="bold", zorder=4)

    # The same curvature in opposite directions separates A -> B from B -> A.
    curve = f"arc3,rad={min(.23, 1.28 / n)}"
    arrows = nx.draw_networkx_edges(graph, positions, ax=ax, node_size=0,
                                    connectionstyle=curve, arrows=True, arrowsize=17)
    for (source, target), arrow in zip(graph.edges, arrows):
        arrow.set_patchA(boxes[source])
        arrow.set_patchB(boxes[target])

    labels = {(a, b): "\n".join(data["labels"]) or "none" for a, b, data in graph.edges(data=True)}
    nx.draw_networkx_edge_labels(
        graph, positions, ax=ax, edge_labels=labels, connectionstyle=curve,
        node_size=0, label_pos=min(.32, .64 / n ** .5), rotate=True, font_size=10,
        bbox=dict(boxstyle="round,pad=0.4", fc="#f1f1f1", ec="#cccccc", lw=.8),
    )
    fig.savefig(path, facecolor="white")
    fig.clear()


def export_jsonl(source):
    index = 0
    with source.open(encoding="utf-8-sig") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                graph = build_graph(json.loads(line))
            except (ValueError, KeyError, TypeError, IndexError) as error:
                raise ValueError(f"{source}, line {line_number}: {error}") from error
            save_graph(graph, source.with_name(f"{index}.png"))
            index += 1
    print(f"{source.name} -> {index} PNG files in {source.parent}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", nargs="?", type=Path, help="Optional path to a specific JSONL file")
    args = parser.parse_args()
    export_jsonl(args.jsonl or latest_jsonl())
