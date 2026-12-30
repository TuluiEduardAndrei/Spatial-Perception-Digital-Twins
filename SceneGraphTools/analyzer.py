import json
from pathlib import Path
import matplotlib.pyplot as plt

# Enum order from Unity's SemanticSceneGraph.cs
RELATIONS = {
    "spatial": ("NEAR", "FAR_FROM", "HIGHER_THAN", "LOWER_THAN", "ABOVE", "LEFT_OF", "RIGHT_OF"),

    "support": ("SUPPORTS", "STANDING_ON"),

    "comparative": ("SAME_CLASS_AS", "SIMILAR_COLOR_AS", "DARKER_THAN", "LIGHTER_THAN", "BIGGER_THAN", "SMALLER_THAN"),
}

def load_graphs(file_path: Path) -> list[dict]:
    graphs = []

    with file_path.open("r", encoding="utf-8-sig") as file:
        for line in file:
            if line.strip():
                graphs.append(json.loads(line))

    return graphs


def extract_nodes(graph: dict) -> set[str]:
    nodes = set()

    for node in graph["nodes"]:
        nodes.add(node["objectId"])

    return nodes


def extract_edges(graph: dict) -> set[tuple[str, str]]:
    edges = set()

    for edge in graph["edges"]:
        source = edge["sourceId"]
        target = edge["targetId"]

        edges.add((source, target))

    return edges


def extract_relationships(graph: dict) -> set[tuple[str, str, str]]:
    relationships = set()

    for edge in graph["edges"]:
        source = edge["sourceId"]
        target = edge["targetId"]

        for category, names in RELATIONS.items():
            for value in edge[category]:
                relationship = names[value]

                relationships.add((source, relationship, target))

    return relationships


def jaccard_similarity(A: set, B: set):
    intersection = A & B
    union = A | B

    if not union:
        return 1.0

    return len(intersection) / len(union)


def graph_similarity(previous_graph: dict, current_graph: dict):

    node_weight = 0.5
    edge_weight = 0.2
    relationship_weight = 0.3

    node_similarity = jaccard_similarity(extract_nodes(previous_graph), extract_nodes(current_graph))

    edge_similarity = jaccard_similarity(extract_edges(previous_graph), extract_edges(current_graph))

    relationship_similarity = jaccard_similarity(extract_relationships(previous_graph), extract_relationships(current_graph))

    return node_weight * node_similarity + edge_weight * edge_similarity + relationship_weight * relationship_similarity


def graph_change_rate(similarity: float):
    return 1.0 - similarity


def find_convergence(graph_ids: list[int], similarities: list[float],
                     threshold: float = 0.98) -> list[int | None]:

    convergence_ids = []
    convergence_id = None

    for graph_id, similarity in zip(graph_ids, similarities):
        if similarity >= threshold:
            if convergence_id is None:
                convergence_id = graph_id
        else:
            convergence_id = None

        convergence_ids.append(convergence_id)

    return convergence_ids


def plot_convergence(graph_ids: list[int], similarities: list[float],
                     convergence_id: int | None, threshold: float = 0.98):

    percentages = [similarity * 100 for similarity in similarities]

    plt.figure(figsize=(12, 6))

    plt.plot(graph_ids, percentages, color="blue", label="Graph Similarity")

    plt.axhline(y=threshold * 100, color="red", linestyle="--",
                label=f"Convergence Threshold ({threshold:.0%})")

    if convergence_id is not None:
        plt.axvline(x=convergence_id, color="green", linestyle="--",
                    label=f"Convergence Graph ID: {convergence_id}")

    plt.title("Semantic Scene Graph Convergence")
    plt.xlabel("Graph ID")
    plt.ylabel("Graph Similarity (%)")
    plt.ylim(0, 105)
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()


def main():
    folder = Path.home() / "Desktop" / "Graphs"
    file_path = max(folder.glob("graphs_*.  jsonl"), key=lambda p: p.stat().st_mtime)

    graphs = load_graphs(file_path)

    if len(graphs) < 2:
        print("At least two graphs are required.")
        return

    graph_ids = []
    similarities = []
    change_rates = []

    for i in range(1, len(graphs)):
        previous_graph = graphs[i - 1]
        current_graph = graphs[i]

        similarity = graph_similarity(previous_graph, current_graph)
        change_rate = graph_change_rate(similarity)

        graph_ids.append(current_graph["graphId"])
        similarities.append(similarity)
        change_rates.append(change_rate)

    convergence_ids = find_convergence(graph_ids, similarities)

    print(f"{'Graph ID':<15}"
          f"{'Similarity':<18}"
          f"{'Convergence ID':<18}")

    print("-" * 69)

    for i in range(len(graph_ids)):
        print(f"{graph_ids[i]:<15}"
              f"{similarities[i]:<18.2%}"
              f"{str(convergence_ids[i]):<18}")

    convergence_id = convergence_ids[-1]

    if convergence_id is not None:
        print(f"\nConvergence Graph ID: {convergence_id}")
    else:
        print("\nGraph has not converged.")

    plot_convergence(graph_ids, similarities, convergence_id)


if __name__ == "__main__":
    main()














