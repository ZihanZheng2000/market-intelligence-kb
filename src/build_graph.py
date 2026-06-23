"""Build a supply-chain / market-relationship graph from relations.jsonl.

AXTI sits at the center; each relation's object becomes a connected node,
with the relation type stored as an edge attribute. Saved as both a
.graphml file (for downstream tools) and a static .png visualization.
"""

import matplotlib

matplotlib.use("Agg")  # headless rendering, no display needed

import matplotlib.pyplot as plt
import networkx as nx

from config import GRAPH_GRAPHML_PATH, GRAPH_PNG_PATH, RELATIONS_PATH, TICKER, ensure_dirs
from utils import read_jsonl

# Color edges/nodes by relation type so the PNG is easy to read at a glance.
_RELATION_COLORS = {
    "produces": "#2a9d8f",
    "supplies": "#2a9d8f",
    "depends_on": "#e76f51",
    "competes_with": "#e9c46a",
    "serves_market": "#264653",
    "exposed_to": "#6a4c93",
    "benefits_from": "#43aa8b",
    "at_risk_from": "#d62828",
    "customer_of": "#577590",
    "supplier_of": "#577590",
    "related_to": "#adb5bd",
}
_DEFAULT_COLOR = "#adb5bd"


def build_graph(relations_path=RELATIONS_PATH, ticker: str = TICKER) -> nx.DiGraph:
    """Construct a directed graph from relation records.

    Each relation (subject, relation, object) becomes an edge subject ->
    object, labeled with the relation type and carrying evidence/source
    metadata for traceability.
    """
    graph = nx.DiGraph()
    relations = read_jsonl(relations_path)

    graph.add_node(ticker, node_type="company")

    for rel in relations:
        subject = rel["subject"]
        obj = rel["object"]

        if subject not in graph:
            graph.add_node(subject, node_type="company" if subject == ticker else "entity")
        if obj not in graph:
            graph.add_node(obj, node_type="entity")

        graph.add_edge(
            subject,
            obj,
            relation=rel["relation"],
            relation_id=rel.get("relation_id", ""),
            evidence=rel.get("evidence", "")[:200],
            source_file=rel.get("source_file", ""),
            chunk_id=rel.get("chunk_id", ""),
            confidence=rel.get("confidence", ""),
        )

    return graph


def save_graph(graph: nx.DiGraph, graphml_path=GRAPH_GRAPHML_PATH, png_path=GRAPH_PNG_PATH) -> None:
    """Persist the graph as .graphml and render a static .png layout."""
    ensure_dirs()
    graphml_path.parent.mkdir(parents=True, exist_ok=True)

    nx.write_graphml(graph, graphml_path)
    print(f"[build_graph] Wrote graph ({graph.number_of_nodes()} nodes, "
          f"{graph.number_of_edges()} edges) -> {graphml_path}")

    _render_png(graph, png_path)


def _render_png(graph: nx.DiGraph, png_path) -> None:
    if graph.number_of_nodes() == 0:
        print("[build_graph] Empty graph; skipping PNG render.")
        return

    plt.figure(figsize=(14, 10))
    pos = nx.spring_layout(graph, k=0.9, seed=42)

    node_colors = ["#f4a261" if d.get("node_type") == "company" else "#90e0ef" for _, d in graph.nodes(data=True)]
    node_sizes = [2200 if d.get("node_type") == "company" else 1400 for _, d in graph.nodes(data=True)]

    edge_colors = [_RELATION_COLORS.get(d.get("relation"), _DEFAULT_COLOR) for _, _, d in graph.edges(data=True)]

    nx.draw_networkx_nodes(graph, pos, node_color=node_colors, node_size=node_sizes, edgecolors="black", linewidths=0.5)
    nx.draw_networkx_labels(graph, pos, font_size=8)
    nx.draw_networkx_edges(graph, pos, edge_color=edge_colors, arrows=True, arrowsize=12, width=1.5, connectionstyle="arc3,rad=0.05")

    edge_labels = {(u, v): d.get("relation", "") for u, v, d in graph.edges(data=True)}
    nx.draw_networkx_edge_labels(graph, pos, edge_labels=edge_labels, font_size=6)

    plt.title("AXTI Supply-Chain / Market Relationship Graph")
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(png_path, dpi=150)
    plt.close()
    print(f"[build_graph] Rendered graph PNG -> {png_path}")


def build_and_save_graph() -> nx.DiGraph:
    graph = build_graph()
    save_graph(graph)
    return graph


if __name__ == "__main__":
    build_and_save_graph()
