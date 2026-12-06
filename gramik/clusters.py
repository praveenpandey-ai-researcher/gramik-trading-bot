"""
Clusters: which vendors and buyers trade with each other.

Design: hub-based clusters.
  - A few hub towns are chosen: the main trading centres where distributors sit.
  - Every district joins the cluster of its NEAREST hub (by straight-line distance).
  - A buyer is matched with vendors in their own cluster; distance between districts
    inside the cluster is used for ranking.
  - If the buyer's cluster has nothing, the bot points to the nearest other cluster.

Why not one cluster per district? Every vendor would be "0 km" from the buyer, so distance
could not help rank matches. Why not k-means? No real data to learn from, the groups could
change between runs, and it is hard to explain. Hubs follow how fertiliser trade actually
flows: from distributors in big towns out to the retailers around them.

Hub list is an assumption; adding a district only needs its coordinates in the catalogue.
Run `python -m gramik.clusters` to print the clusters and run the self-test.
"""

from gramik.catalogue import LOCATIONS, distance_km

HUBS = ["Lucknow", "Kanpur", "Sitapur", "Ayodhya"]


def _nearest_hub(district):
    return min(HUBS, key=lambda hub: distance_km(district, hub))


# district -> cluster name (the hub), worked out once at import
CLUSTER_OF = {district: _nearest_hub(district) for district in LOCATIONS}
CLUSTERS = {hub: [d for d in LOCATIONS if CLUSTER_OF[d] == hub] for hub in HUBS}


def cluster_of(district):
    """'Barabanki' -> 'Lucknow'. None for a district we don't serve."""
    return CLUSTER_OF.get(district)


def districts_in(cluster):
    """'Lucknow' -> ['Lucknow', 'Barabanki', 'Raebareli']"""
    return CLUSTERS.get(cluster, [])


def other_clusters_by_distance(district):
    """
    Other clusters, nearest first, for "nothing here, try ...".
    Distance = from the buyer's district to the closest district of that cluster
    (an Ayodhya buyer is 101 km from Barabanki, which is in the Lucknow cluster).
    Returns [(cluster, km, closest_district), ...].
    """
    own = cluster_of(district)
    out = []
    for hub, members in CLUSTERS.items():
        if hub == own:
            continue
        closest = min(members, key=lambda d: distance_km(district, d))
        out.append((hub, distance_km(district, closest), closest))
    return sorted(out, key=lambda x: x[1])


def _self_test():
    print("Clusters:")
    for hub, members in CLUSTERS.items():
        detail = ", ".join(f"{d} ({distance_km(d, hub):.0f} km)" for d in members)
        print(f"  {hub:<8} -> {detail}")
    print()

    cases = [
        ("Barabanki joins Lucknow", cluster_of("Barabanki"), "Lucknow"),
        ("Unnao joins Kanpur (19 km, not Lucknow 57 km)", cluster_of("Unnao"), "Kanpur"),
        ("Hardoi joins Sitapur", cluster_of("Hardoi"), "Sitapur"),
        ("Raebareli joins Lucknow", cluster_of("Raebareli"), "Lucknow"),
        ("Ayodhya is on its own", districts_in("Ayodhya"), ["Ayodhya"]),
        ("unknown district", cluster_of("Gorakhpur"), None),
        ("every district is in exactly one cluster",
         sorted(d for m in CLUSTERS.values() for d in m), sorted(LOCATIONS)),
        ("nearest to Ayodhya is Lucknow cluster (via Barabanki)",
         other_clusters_by_distance("Ayodhya")[0][::2], ("Lucknow", "Barabanki")),
        # Hardoi -> Unnao 101 km (Kanpur cluster) beats Hardoi -> Lucknow 102 km
        ("nearest to Hardoi is Kanpur cluster (via Unnao)",
         other_clusters_by_distance("Hardoi")[0][::2], ("Kanpur", "Unnao")),
    ]
    failed = 0
    for label, got, want in cases:
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {label:<52} got={got!r}" + ("" if ok else f"  want={want!r}"))
    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    return failed == 0


if __name__ == "__main__":
    import sys
    sys.exit(0 if _self_test() else 1)
