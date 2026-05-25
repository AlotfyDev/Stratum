"""Ingest the Stratum taxonomy graph into Kuzu DB + FAISS vector index."""

from adapters.factory import AdapterFactory
from adapters.pipelines.taxonomy import TaxonomyIngestionPipeline
from adapters.stages.taxonomy_load import TaxonomyLoader
from taxonomy.main import build_main_taxonomy

DIMENSION = 384


def export_taxonomy_database(graph_db_path: str, faiss_path: str) -> dict:
    embedder = AdapterFactory.create_embedding()
    graph = AdapterFactory.create_graph(graph_db_path)
    vector_index = AdapterFactory.create_vector_index(DIMENSION, "ip")
    taxonomy = build_main_taxonomy()
    loader = TaxonomyLoader()
    pipeline = TaxonomyIngestionPipeline(embedder, graph, vector_index, loader)
    result = pipeline.run(taxonomy)
    vector_index.save(faiss_path)
    return result


if __name__ == "__main__":
    embedder = AdapterFactory.create_embedding()
    graph = AdapterFactory.create_graph(":memory:")
    vector_index = AdapterFactory.create_vector_index(DIMENSION, "ip")
    taxonomy = build_main_taxonomy()

    loader = TaxonomyLoader()
    pipeline = TaxonomyIngestionPipeline(embedder, graph, vector_index, loader)
    result = pipeline.run(taxonomy)

    print(f"Ingested {result['nodes_created']} nodes, "
          f"{result['edges_created']} edges, "
          f"FAISS {result['vector_index_size']} vectors")

    # ── Validation: sample relationships ──
    rows = graph.execute(
        "MATCH (n:TaxonomyNode)-[r]->(m:TaxonomyNode) "
        "RETURN n.name, type(r), m.name LIMIT 5"
    )
    print("\nSample relationships:")
    for row in rows:
        print(f"  {row['n.name']} -[{row['type(r)']}]-> {row['m.name']}")

    # ── Validation: semantix search ──
    query_emb = embedder.embed_query("file system node hierarchy")
    ids, dists = vector_index.search(query_emb, 5)
    print("\nSemantic search for 'file system node hierarchy':")
    for sid, d in zip(ids, dists):
        node_rows = graph.execute(
            "MATCH (n:TaxonomyNode) WHERE n.id = $id "
            "RETURN n.name, n.description",
            {"id": sid},
        )
        for nr in node_rows:
            desc = nr["n.description"] or "(no description)"
            print(f"  [{sid}] {nr['n.name']} ({d:.4f}): {desc}")

    # ── Validation: classification lookups via enum rels ──
    print("\nNode type classification samples:")
    type_rows = graph.execute(
        "MATCH (n:TaxonomyNode)-[:has_node_type]->(t:NodeType) "
        "RETURN n.name, t.name LIMIT 5"
    )
    for row in type_rows:
        print(f"  {row['n.name']} :: {row['t.name']}")

    print("\nDomain classification samples:")
    domain_rows = graph.execute(
        "MATCH (n:TaxonomyNode)-[:has_domain]->(d:DomainType) "
        "RETURN n.name, d.name LIMIT 5"
    )
    for row in domain_rows:
        print(f"  {row['n.name']} -> {row['d.name']}")

    print("\nStatus breakdown:")
    status_rows = graph.execute(
        "Match (s:Status)<-[:has_status]-(n:TaxonomyNode) "
        "RETURN s.name, count(n) as cnt ORDER BY cnt DESC"
    )
    for row in status_rows:
        print(f"  {row['s.name']}: {row['cnt']}")
