# -*- coding: utf-8 -*-
"""
Created on Thu Apr  3 10:39:50 2025

@author: aleksandar
"""
import networkx as nx
import numpy as np
from sklearn.cluster import KMeans
from scipy.sparse.linalg import eigsh
def compute_subtree_momentum(G, subtree=False):
    """Compute total load momentum in a given subtree."""
    if subtree:
        return sum(G.nodes[n]["momentum"] for n in subtree)
    else:
        return sum(G.nodes[n]['momentum'] for n in list(G.nodes()))

def find_best_cut(G):
    """Find the best edge to cut that minimizes momentum difference between subtrees."""
    best_cut = None
    min_diff = float("inf")

    for edge in G.edges():
        G_temp = G.copy()
        G_temp.remove_edge(*edge)  # Simulate cut
        
        # Get two connected components
        components = list(nx.connected_components(G_temp))
        if len(components) != 2:
            continue  # Should always be two parts, but just in case
        
        momentum_1 = compute_subtree_momentum(G, components[0])
        momentum_2 = compute_subtree_momentum(G, components[1])
        diff = abs(momentum_1 - momentum_2)

        if diff < min_diff:
            min_diff = diff
            best_cut = edge

    return best_cut

def recursive_partition(G, k):
    """Recursively partition the tree into k clusters."""
    clusters = []
    
    def partition_tree(G, k):
        if k == 1:
            clusters.append(set(G.nodes()))  # Add the remaining tree as a cluster
            return

        best_cut = find_best_cut(G)
        if not best_cut:
            clusters.append(set(G.nodes()))
            return
        
        G.remove_edge(*best_cut)  # Perform the best cut

        # Get the resulting subtrees
        subtrees = list(nx.connected_components(G))

        # Recur on both subtrees
        partition_tree(G.subgraph(subtrees[0]).copy(), k // 2)
        partition_tree(G.subgraph(subtrees[1]).copy(), k // 2)

    partition_tree(G.copy(), k)
    return clusters

import heapq

def greedy_k_partition(G, k):
    """Recursively partition the tree into k balanced clusters."""
    initial_cluster = set(G.nodes())
    clusters = [initial_cluster]
    
    # Max-heap: store (-momentum, cluster)
    pq = [(-compute_subtree_momentum(G, initial_cluster), initial_cluster)]  

    while len(clusters) < k:
        if not pq:
            break  # No more clusters to split

        # Pick the most imbalanced cluster (largest momentum)
        _, cluster_to_split = heapq.heappop(pq)

        # Create a subgraph from the cluster to split
        subG = G.subgraph(cluster_to_split).copy()
        best_cut = find_best_cut(subG)
        
        if not best_cut:
            continue  # No valid cut found, move on

        subG.remove_edge(*best_cut)
        subtrees = list(nx.connected_components(subG))
        if len(subtrees) < 2:
            continue  # Avoid issues if the cut resulted in a single component

        # Replace the original cluster with two new sub-clusters
        clusters.remove(cluster_to_split)
        clusters.extend(subtrees)

        # Push the new sub-clusters into the priority queue
        for subtree in subtrees:
            heapq.heappush(pq, (-compute_subtree_momentum(G, subtree), subtree))

    return clusters


def find_best_cut_alek(G,k):
    """Find the best edge to cut that minimizes momentum difference between subtrees."""
    best_cut = None
    min_net_diff = float("inf")
    min_diff = float("inf")
    mom1 = float("inf")#debugging
    mom2 = float ("inf")#debugging
    expected_difference = compute_subtree_momentum(G)*(k-2)/k
    print(f"Expected difference for k = {k} is {expected_difference}.")
    for edge in G.edges():
        G_temp = G.copy()
        G_temp.remove_edge(*edge)  # Simulate cut
        
        # Get two connected components
        components = list(nx.connected_components(G_temp))
        if len(components) != 2:
            continue  # Should always be two parts, but just in case
        
        momentum_1 = compute_subtree_momentum(G, components[0])
        momentum_2 = compute_subtree_momentum(G, components[1])
        diff = abs(momentum_1 - momentum_2)
        
        net_diff = abs(diff-expected_difference)
        if net_diff < min_net_diff:
            min_net_diff = net_diff
            min_diff = diff
            best_cut = edge
            mom1 = momentum_1
            mom2 = momentum_2
    print(f"The minimum difference for k = {k} is {min_diff} while the minimum net difference is {min_net_diff}. Edge to cut is {best_cut}")
    print(f"The momentum of the first subgraph is {mom1} and the second {mom2}.")
    return best_cut

def recursive_partition_alek(G, k):
    """Recursively partition the tree into k clusters."""
    clusters = []
    
    def partition_tree(G, k):
        if k == 1:
            print('Just one cluster left')
            clusters.append(set(G.nodes()))  # Add the remaining tree as a cluster
            return
        best_cut = find_best_cut_alek(G,k)
        if not best_cut:
            print('There')
            clusters.append(set(G.nodes()))
            return
        print(f"Removing edge {best_cut}...")
        G.remove_edge(*best_cut)  # Perform the best cut

        # Get the resulting subtrees
        subtrees = list(nx.connected_components(G))
        
        momentum_1 = compute_subtree_momentum(G, subtrees[0])
        momentum_2 = compute_subtree_momentum(G, subtrees[1])
        if momentum_1>=momentum_2:
            clusters.append(set(G.subgraph(subtrees[1]).nodes()))
            partition_tree(G.subgraph(subtrees[0]).copy(), k-1)
        else:
            clusters.append(set(G.subgraph(subtrees[0]).nodes()))
            partition_tree(G.subgraph(subtrees[1]).copy(), k-1)
        print(f"{k} - {momentum_1} - {momentum_2}")
    print('Entering..')
    partition_tree(G.copy(), k)
    return clusters

def run_load_flow(feeder,root):
    import pandapower as pp
    net = pp.create_empty_network()
    pp.create_std_type(net, {
    "c_nf_per_km": 210,
    "r_ohm_per_km": 0.4442,
    "x_ohm_per_km": 0.0823,
    "max_i_ka": 0.176,
    "type": "cs"  # or "ol" for overhead line
}, name="NAVY 4x70SE", element="line")
    bus_mapping = {}  # to store mapping of your bus_id to pandapower index
    busbars = list(set(feeder['start_id'].to_list() + feeder['end_ids'].to_list()))
    for bus in busbars:
        bus_index = pp.create_bus(net, vn_kv=0.38, name=bus)
        bus_mapping[bus] = bus_index
    for _, row in feeder.iterrows():
        pp.create_line(
            net,
            from_bus=bus_mapping[row['from_bus']],
            to_bus=bus_mapping[row['to_bus']],
            length_km=row['length_km'],
            std_type=row['line_type'],
            name="Line_" + str(_)
        )
        
    