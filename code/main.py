# -*- coding: utf-8 -*-
"""
LV Network Design Pipeline for GISEle Local
Orchestrates the low-voltage routing pipeline.
"""
import geopandas as gpd
import pandas as pd
import numpy as np
from shapely.ops import unary_union, linemerge, split, nearest_points
from shapely.geometry import LineString, Point, MultiLineString
import math
import warnings
import networkx as nx
from networkx.algorithms.approximation import steiner_tree
from collections import Counter
from algorithms import *
import pandapower as pp
import pandapower.shortcircuit as sc
from scipy.spatial import Delaunay
from itertools import combinations
from pathlib import Path
import json

warnings.simplefilter("ignore")

def define_breakers():
    types = ['Breaker 60A','Breaker 100A','Breaker 160A','Breaker 200A','Breaker 250A','Breaker 400A','Breaker 630A','Breaker 800A']
    allowed_current = [60,100,160,200,250,400,630,800]
    breakers_df = pd.DataFrame({'Name':types,'Inom':allowed_current})
    return breakers_df
def find_breaker(current):
    match = breakers_df[breakers_df['Inom'] >= current].sort_values('Inom')
    return match['Inom'].iloc[0] if not match.empty else None
def define_line_types():
    types_currents = [141,176,246,276]
    types = ['NAYY 4x50 SE','NAVY 4x70 SE','NAYY 4x120 SE','NAYY 4x150 SE']
    types_df = pd.DataFrame({'Name':types,'Inom':types_currents})
    return types_df
def find_smallest_conductor(current):
    match = types_df[types_df['Inom'] >= current].sort_values('Inom')
    return match['Name'].iloc[0] if not match.empty else None
types_df = define_line_types()
breakers_df = define_breakers()
def intersection_points(streets,points):
    intersections = []
    points2 = points.copy()
    streets2 =streets.copy()
    next_ID = points.index.max()+1
    while True:
        break_flag=False
        for i, line1 in streets2.iterrows():
            for j, line2 in streets2.iterrows():
               
                if i < j and len(list(set([line1.start_point_id,line2.start_point_id,line1.end_point_id,line2.end_point_id])))==4:  # To avoid checking pairs twice and lines that are consecutive
                    intersection = line1.geometry.intersection(line2.geometry)
                    if intersection.is_empty:
                        continue
                    if intersection.geom_type == 'Point':  # Check if the intersection is a point
                        print('Intersection')
                        intersections.append(intersection)
                        points2.loc[next_ID,'geometry'] = intersection
                        
                        line_add1 = {'start_point_id':line1.start_point_id,'end_point_id':next_ID,'geometry': LineString([points2.loc[line1.start_point_id,'geometry'],points2.loc[next_ID,'geometry']])}
                        line_add2 = {'start_point_id':next_ID,'end_point_id':line1.end_point_id,'geometry': LineString([points2.loc[next_ID,'geometry'],points2.loc[line1.end_point_id,'geometry']])}
                        line_add3 = {'start_point_id':line2.start_point_id,'end_point_id':next_ID,'geometry': LineString([points2.loc[line2.start_point_id,'geometry'],points2.loc[next_ID,'geometry']])}
                        line_add4 = {'start_point_id':next_ID,'end_point_id':line2.end_point_id,'geometry': LineString([points2.loc[next_ID,'geometry'],points2.loc[line2.end_point_id,'geometry']])}
                        next_ID+=1
                        streets_to_add = gpd.GeoDataFrame([line_add1,line_add2,line_add3,line_add4], crs=streets.crs)
                        streets2 = streets2.drop([i,j])
                        #streets_to_add = streets_to_add[streets_to_add.geometry.length>1]

                        streets2 = gpd.GeoDataFrame(pd.concat([streets2, streets_to_add], ignore_index=True))
                        streets2.reset_index(inplace=True,drop=True)
                        break_flag=True
                        break
            if break_flag:
                break
       
        if i==len(streets2)-1 & j==len(streets2)-1:
            break
    points2 = points2[(points2.index.isin(streets2.start_point_id.to_list())) | (points2.index.isin(streets2.end_point_id.to_list()))]
    #streets2['start_point_id'] = streets2.geometry.apply(lambda x: points2[points2.geometry == Point(x.coords[0])].index.values[0])
    #streets2['end_point_id'] = streets2.geometry.apply(lambda x: points2[points2.geometry == Point(x.coords[-1])].index.values[0])
    return streets2,points2  

def lines_to_segments(streets,max_distance):
    points=[]
    segments = []
    for i,street in streets.iterrows():
        for i in range(1,len(street.geometry.coords)):
            start=Point(street.geometry.coords[i - 1])
            end =  Point(street.geometry.coords[i])
            segment_length = start.distance(end)
            if segment_length>max_distance:
                n_segments = math.ceil(segment_length/max_distance)
                segment_points = [start]
                for seg in range(1,n_segments):
                    print(seg)
                    dist = segment_length*seg/n_segments
                    new_point = LineString([start,end]).interpolate(dist)
                    segment_points.append(new_point)
                segment_points.append(end)
                points.extend(segment_points)
                for i in range(len(segment_points)-1):
                    segment = LineString([segment_points[i], segment_points[i + 1]])
                    segments.append(segment)
            else:
                points.append(start) # Add start point
                points.append(end)
                line = LineString([start,end])
                segments.append(line)
    gdf_points = gpd.GeoDataFrame(geometry=points,crs=streets.crs)
    # 3. Assign unique IDs to each point
    # 4. Optional: If you want to ensure no duplicate points, you can drop duplicates
    gdf_points = gdf_points.drop_duplicates(subset=['geometry'])
    gdf_points['point_id'] = range(1, len(gdf_points) + 1) 
    
    segments = gpd.GeoDataFrame(geometry=segments,crs=streets.crs)
    segments['start_point_id'] = segments.geometry.apply(lambda x: gdf_points[gdf_points.geometry == Point(x.coords[0])].point_id.values[0])
    segments['end_point_id'] = segments.geometry.apply(lambda x: gdf_points[gdf_points.geometry == Point(x.coords[-1])].point_id.values[0])
    gdf_points.set_index('point_id',inplace=True)
    return segments,gdf_points
    
def find_nearest(point, gdf):
    nearest_geom = nearest_points(point, gdf.unary_union)[1]  # Find nearest geometry
    return gdf.geometry.sindex.nearest(nearest_geom)[1][0]
def calculate_edges_to_root(G, root):
    """Calculate the edges from each node to the root in a Steiner tree."""
    
    # Step 1: Initialize a dictionary to store edges from each node to the root
    edges_to_root = {node: [] for node in G.nodes()}
    
    # Step 2: Perform a BFS starting from the root to find the paths (in terms of edges)
    for node in G.nodes():
        # Step 3: Use BFS to find the path from the current node to the root (in terms of edges)
        if node == root:
            edges_to_root[node] = []  # No edges for the root node (it is already at the root)
        else:
            try:
                # Use BFS to find the path from the node to the root
                path = nx.shortest_path(G, source=node, target=root)
                
                # Convert the node path to an edge path
                edges = [(path[i], path[i + 1]) for i in range(len(path) - 1)]
                edges_to_root[node] = edges  # Store the edges that make up the path to the root
            except nx.NetworkXNoPath:
                edges_to_root[node] = []  # If there's no path, store an empty list
    
    # Return the edges for all nodes
    return edges_to_root
def compute_downstream_load(steiner,path_to_root, root):
    for edge in steiner.edges():
        steiner.edges[edge]['Load'] = 0
    
    for node in steiner.nodes():
        load = steiner.nodes[node]['Load']
        path = path_to_root[node]
        for p in path:
            steiner.edges[p]['Load']+=load
    
    return steiner

def characterize(path_to_root,steiner):
    outcome = {}
    for node in steiner.nodes():
        load = steiner.nodes[node]['Load']
        if load>0:
            dist = sum([steiner.edges[edge]['length'] for edge in path_to_root[node]])
            outcome[node] = (load,dist,load*dist)
    return outcome
def feeder_to_lines(feeder,loads,points):
    feeder_modify = feeder.copy()
    feeder_edges = list(feeder_modify.edges())
    all_nodes = [node for edge in feeder_edges for node in edge]


    node_counts = Counter(all_nodes)
    end_nodes = [node for node, count in node_counts.items() if count == 1 or count > 2]
    end_nodes.extend(loads)
    end_nodes = list(set(end_nodes))
    next_node = end_nodes[0]
    edges_current_line=[]
    lines = []
    while True:
        print(f"Current node is {next_node}")
        next_edge = list(feeder_modify.edges(next_node))[0]
        print(f"Next edge is {next_edge}")
        edges_current_line.append(next_edge)
        print(f"Add edge {next_edge}")
        feeder_modify.remove_edge(*next_edge)
        #print(feeder_modify.edges())
        if len(feeder_modify.edges())==0:
            lines.append(edges_current_line)
            print('Empty feeder - exit')
            break
        else:
            next_node = next_edge[0] if next_edge[0] not in [node for edge in edges_current_line for node in edge] else next_edge[1]
            if next_node in end_nodes:
                lines.append(edges_current_line)
                edges_current_line=[]
                leftover_end_nodes =[end_node for end_node in end_nodes if end_node in [node for edge in list(feeder_modify.edges()) for node in edge]]
                next_node = leftover_end_nodes[0]
    all_lines = []
    start_ids=[]
    end_ids =[]
    for line in lines :
        term_nodes = [node for node, count in Counter([node for edge in line for node in edge]).items() if count == 1]
        line_geom = []
        for segment in line:
            start = points.loc[segment[0],'geometry']
            end =  points.loc[segment[1],'geometry']
            line_geom.append(LineString([start,end]))
        all_lines.append(MultiLineString(line_geom))
        start_ids.append(term_nodes[0])
        end_ids.append(term_nodes[1])
    lines_gdf = gpd.GeoDataFrame({'start_id':start_ids,'end_ids':end_ids},geometry=all_lines,crs=points.crs)
    return lines_gdf

def  add_loads_to_graph(steiner_subgraph,gdf_points2,loads):
    pass

def delaunay_triangulation(new_points,crs):
    tocki = new_points['geometry'].values
    number_points = new_points.shape[0]

    # arr = np.zeros([number_points,2])
    # counter=0
    # for i in tocki:
    #     x = i.xy[0][0]
    #     y=i.xy[1][0]
    #     arr[counter,0] = x
    #     arr[counter,1] = y
    #     counter+=1
    arr = np.array([[i.xy[0][0],i.xy[1][0]] for i in tocki])

    tri = Delaunay(arr)
    triangle_sides = tri.simplices
   
    
    final_sides = [tuple(comb) for sublist in triangle_sides for comb in combinations(sublist, 2)]
    
    final_sides = []
    for i in triangle_sides:
        a=i[0]
        b=i[1]
        c=i[2]
        if a>b:
            final_sides.append((i[0],i[1]))
        else:
            final_sides.append((i[1], i[0]))
        if b>c:
            final_sides.append((i[1],i[2]))
        else:
            final_sides.append((i[2], i[1]))
        if a>c:
            final_sides.append((i[0],i[2]))
        else:
            final_sides.append((i[2], i[0]))
    final_sides2 = list(set(final_sides))
    
    print('Delaunay finished')
   
    
    id1 = [i for i,j in final_sides2]
    id2 = [j for i,j in final_sides2]
    df1 = new_points.loc[id1]
    df2 = new_points.loc[id2]
    loc1 = [[pt.xy[0][0],pt.xy[1][0]] for pt in df1.geometry]
    loc2 = [[pt.xy[0][0],pt.xy[1][0]] for pt in df2.geometry]
    length = [math.dist(loc1[i],loc2[i]) for i in range(len(loc1))]
    geometry = [LineString([loc1[i],loc2[i]]) for i in range(len(loc1))]
    edges_DT = gpd.GeoDataFrame({'ID1':id1,'ID2':id2,'length':length},geometry=geometry,crs=crs)

        
    return edges_DT

def set_initial_line_types(network_df,all_points,root,CF=0.8):
    power_factor=0.9
    CF1=1.09
    import pandapower as pp
    net = pp.create_empty_network()
    pp.create_std_type(net, {
    "c_nf_per_km": 0,
    "r_ohm_per_km": 0,
    "x_ohm_per_km": 0.0823,
    "max_i_ka": 0.5,
    "type": "cs" }, name="FAKE", element="line")
    
    busbars = list(set(network_df['start_id'].to_list()+network_df['end_ids'].to_list()))
    bus_mapping = {}  # to store mapping of your bus_id to pandapower index
    for bus in busbars:
        bus_index = pp.create_bus(net, vn_kv=0.38, name=str(bus))
        bus_mapping[bus] = bus_index
    for i,row in network_df.iterrows():
        pp.create_line(net,from_bus=bus_mapping[row['start_id']],
        to_bus=bus_mapping[row['end_ids']],length_km=row['geometry'].length/1000,std_type='FAKE',#NAYY 4x120 SE
        name="Line_" + str(i)
    )
    for load in busbars:
        p_load = all_points.loc[load,'P [kW]']
        if not np.isnan(all_points.loc[load,'P [kW]']):
            print('HERE')
            pp.create_load(net,bus=bus_mapping[load],p_mw=p_load/1000*CF,
                q_mvar=p_load/2000*CF,name="Load_" + str(load))
    pp.create_ext_grid(net, bus=bus_mapping[root], vm_pu=1.0, s_sc_max_mva=5.36, name="Grid Connection")
    pp.runpp(net)
    print(net.res_line)
    network_df['P [kW]'] = net.res_line['p_from_mw'].abs()*1000
    network_df['I [A]'] = network_df['P [kW]']/power_factor/0.38/1.73
    network_df['Breaker [A]'] = [find_breaker(network_df.loc[network_df['Feeder']==row['Feeder'],'I [A]'].max()*CF1) for i,row in network_df.iterrows()]
    network_df['Conductor']=(network_df['Breaker [A]']/0.91).apply(find_smallest_conductor)
    network_df['Conductor_order'] =[types_df.index[types_df['Name']==cond].values[0] for cond in network_df['Conductor']]
    network_df['Conductor_Inom'] =[types_df.loc[types_df['Name']==cond,'Inom'].values[0] for cond in network_df['Conductor']]
    network_df['Conductor_Pnom'] =[types_df.loc[types_df['Name']==cond,'Inom'].values[0]*0.38*1.73 for cond in network_df['Conductor']]
    return network_df
    
def run_powerflow(feeder,root,all_points,Vm=0.9,R=3,CF=0.8,run_sc=True):
    
    net = pp.create_empty_network()
    
    pp.create_std_type(net, {
    "c_nf_per_km": 210,
    "r_ohm_per_km": 0.4442,
    "x_ohm_per_km": 0.0823,
    "max_i_ka": 0.176,
    "type": "cs" }, name="NAVY 4x70 SE", element="line")
    busbars = list(set(feeder['start_id'].to_list()+feeder['end_ids'].to_list()))
    bus_mapping = {}  # to store mapping of your bus_id to pandapower index
    for bus in busbars:
        bus_index = pp.create_bus(net, vn_kv=0.38, name=str(bus))
        bus_mapping[bus] = bus_index
    for i,row in feeder.iterrows():
        pp.create_line(net,from_bus=bus_mapping[row['start_id']],
        to_bus=bus_mapping[row['end_ids']],length_km=row['geometry'].length/1000,std_type=row['Conductor'],
        name="Line_" + str(i)
    )
    for load in busbars:
        p_load = all_points.loc[load,'P [kW]']
        if not np.isnan(all_points.loc[load,'P [kW]']):
            pp.create_load(net,bus=bus_mapping[load],p_mw=p_load/1000*CF,
                q_mvar=p_load/2000*CF,name="Load_" + str(load))
    pp.create_ext_grid(net, bus=bus_mapping[root], vm_pu=1.0, s_sc_max_mva=5.36,rx_max=0.1, name="Grid Connection")
    
    pp.runpp(net)
    bus_Vmin = [k for k, v in bus_mapping.items() if v == net.res_bus['vm_pu'].idxmin()][0]
    Vmin = net.res_bus.vm_pu.min()
    feeder_Vmin = feeder.loc[(feeder['start_id']==bus_Vmin) | (feeder['end_ids']==bus_Vmin),'Feeder'].values[0]
    #print(net.res_bus) 
    #print(net.res_line)
    #print(f"Maximum loading is {net.res_line.loading_percent.max()}.")
    print(f"Minimum voltage is {Vmin} in busbar {bus_Vmin} on feeder {feeder_Vmin}.")
    if run_sc:
        sc.calc_sc(net, fault="3ph", case="max")
        i_sc_min=100000
        i_ratio_min=1000
        for busbar,bus_pp in bus_mapping.items():
            sc.calc_sc(net, fault="3ph", case="max", bus = bus_pp)
            ikss = net.res_bus_sc.ikss_ka.at[bus_pp]
            circuit_breaker = feeder.loc[(feeder['start_id']==busbar)| (feeder['end_ids']==busbar),'Breaker [A]'].values[0]
            if ikss*1000/circuit_breaker<i_ratio_min:
                i_ratio_min = ikss*1000/circuit_breaker
                min_ratio_busbar = busbar
        print(f"The worst ratio short circuit to nominal current of circuit breaker is in busbar {min_ratio_busbar} and has a value of {i_ratio_min}.")
    else:
        i_ratio_min=100
    
    losses = (net.res_line['p_to_mw'] + net.res_line['p_from_mw']).abs().sum()
    print(f"The losses are {round(losses,4)*1000} kW, whereas the active load of the network is {round(1000*net.load['p_mw'].sum())}")
    
    #Check if the conditions are satisfied
    if (Vmin>Vm) & (i_ratio_min>R):
        load_flow_check = True
    else:
        load_flow_check = False
    return load_flow_check,bus_Vmin,feeder_Vmin,Vmin,net.res_bus

def short_circuit_check(feeder,root):
    net = pp.create_empty_network()
    
    pp.create_std_type(net, {
    "c_nf_per_km": 210,
    "r_ohm_per_km": 0.4442,
    "x_ohm_per_km": 0.0823,
    "max_i_ka": 0.176,
    "type": "cs" }, name="NAVY 4x70 SE", element="line")
    busbars = list(set(feeder['start_id'].to_list()+feeder['end_ids'].to_list()))
    bus_mapping = {}  # to store mapping of your bus_id to pandapower index
    for bus in busbars:
        bus_index = pp.create_bus(net, vn_kv=0.38, name=str(bus))
        bus_mapping[bus] = bus_index
    for i,row in feeder.iterrows():
        pp.create_line(net,from_bus=bus_mapping[row['start_id']],
        to_bus=bus_mapping[row['end_ids']],length_km=row['geometry'].length/1000,std_type=row['Conductor'],
        name="Line_" + str(i)
    )
    for load in busbars:
        if load!=root:
            pp.create_load(net,bus=bus_mapping[load],p_mw=0.005,
                q_mvar=0.0025,name="Load_" + str(load))
    pp.create_ext_grid(net, bus=bus_mapping[root], vm_pu=1.0, s_sc_max_mva=5.36,rx_max=0.1,name="Grid Connection")
    sc.calc_sc(net, fault="3ph", case="max")
    i_sc_min=100000
    i_ratio_min=1000
    i_ratio_max = 0
    for busbar,bus_pp in bus_mapping.items():
        sc.calc_sc(net, fault="3ph", case="max", bus = bus_pp)
        ikss = net.res_bus_sc.ikss_ka.at[bus_pp]
        circuit_breaker = feeder.loc[(feeder['start_id']==busbar)| (feeder['end_ids']==busbar),'Breaker [A]'].values[0]
        if ikss<i_sc_min:
            i_sc_min=ikss
            min_sc_busbar = busbar
        if ikss*1000/circuit_breaker<i_ratio_min:
            i_ratio_min = ikss*1000/circuit_breaker

            min_ratio_busbar = busbar
        if ikss*1000/circuit_breaker>i_ratio_max:
            i_ratio_max = ikss*1000/circuit_breaker

            max_ratio_busbar = busbar
    print(f"The worst case short circuit is in busbar {min_sc_busbar} and has a value of {i_sc_min} kA.")
    print(f"The worst ratio short circuit to nominal current of circuit breaker is in busbar {min_ratio_busbar} and has a value of {i_ratio_min}.")
    print(f"The highest ratio short circuit to nominal current of circuit breaker is in busbar {max_ratio_busbar} and has a value of {i_ratio_max}.")


def _auto_utm_crs(gdf: gpd.GeoDataFrame) -> str:
    """Return the EPSG code for the UTM zone that best covers the GeoDataFrame centroid."""
    centroid = gdf.to_crs("EPSG:4326").geometry.union_all().centroid
    zone = int((centroid.x + 180) / 6) + 1
    epsg = 32600 + zone if centroid.y >= 0 else 32700 + zone
    return f"EPSG:{epsg}"


def run_pipeline(data_dir, output_dir, n_feeders=5, CF=0.6, Vm_min=0.95, target_crs=None):
    """
    Run the full LV routing pipeline.

    Parameters
    ----------
    data_dir : pathlib.Path
        Folder containing loads.gpkg, roads.shp, substation.gpkg.
    output_dir : pathlib.Path
        Folder where output .gpkg files will be written.
    n_feeders : int
        Number of feeders to partition the network into.
    CF : float
        Capacity factor.
    Vm_min : float
        Minimum acceptable bus voltage (pu).
    target_crs : str or None
        EPSG string (e.g. "EPSG:32636") to reproject all inputs into before running.
        If None, auto-detected from the UTM zone of the loads centroid.

    Returns
    -------
    dict
        Results dict with keys: all_points, E_DT, steiner, clusters, feeders, feeders_before,
        fixed_roads, points, Vmin, total_length_m, conductor_distribution, n_iterations,
        v_min_progression, trafo_size_kVA, converged, iteration_log
    """
    data_dir = Path(data_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    loads = gpd.read_file(str(data_dir / "loads.gpkg"))
    streets = gpd.read_file(str(data_dir / "roads.shp"))
    substation = gpd.read_file(str(data_dir / "substation.gpkg"))

    # Validate that inputs carry a CRS — fail fast with a clear message.
    for name, gdf in [("loads", loads), ("roads", streets), ("substation", substation)]:
        if gdf.crs is None:
            raise ValueError(
                f"Input file '{name}' has no CRS. Assign one before running "
                f"(e.g. EPSG:4326 for WGS84)."
            )

    # Auto-detect UTM zone from the loads centroid if no CRS was specified.
    if target_crs is None:
        target_crs = _auto_utm_crs(loads)
        print(f"CRS auto-detected: {target_crs}")
    else:
        print(f"CRS from user: {target_crs}")

    substation.to_crs(target_crs, inplace=True)
    streets.to_crs(target_crs, inplace=True)
    loads.to_crs(target_crs, inplace=True)

    # Discretize roads into segments
    fixed_roads, gdf_points = lines_to_segments(streets, max_distance=30)
    fixed_roads2, gdf_points2 = intersection_points(fixed_roads, gdf_points)
    fixed_roads2.to_file(str(output_dir / "fixed_roads.gpkg"), driver='GPKG')
    gdf_points2.to_file(str(output_dir / "points.gpkg"), driver='GPKG')

    # Prepare all points (loads + streets + substation)
    N_S = substation[['P [kW]', 'geometry']]
    N_S['Type'] = 'Substation'
    N_L = loads[['P [kW]', 'geometry']]
    N_L['Type'] = 'Load'
    N_L = N_L[~N_L.geometry.is_empty]
    N_R = gdf_points2.copy()
    N_R['Type'] = 'Street'
    all_points = pd.concat([N_S, N_R, N_L], ignore_index=True)
    all_points.reset_index(inplace=True, drop=True)
    all_points['ID'] = all_points.index
    all_points = gpd.GeoDataFrame(all_points, geometry='geometry', crs=target_crs)
    all_points.to_file(str(output_dir / "all_points.gpkg"), driver='GPKG')

    # Delaunay triangulation
    E_DT = delaunay_triangulation(all_points, target_crs)
    for i, row in E_DT.iterrows():
        type1 = all_points.loc[row['ID1'], 'Type']
        type2 = all_points.loc[row['ID2'], 'Type']
        if type1 == 'Street' and type2 == 'Street':
            E_DT.loc[i, 'Insert'] = 'No'
        else:
            E_DT.loc[i, 'Insert'] = 'Yes'
    E_DT[E_DT['Insert']=='Yes'].to_file(str(output_dir / "E_DT.gpkg"), driver='GPKG')

    # Build graph
    G_new = nx.Graph()
    for idx, row in fixed_roads2.iterrows():
        start_id = row["start_point_id"]
        end_id = row["end_point_id"]
        length = row.geometry.length
        G_new.add_edge(start_id, end_id, length=length, weight=length*0.05)
    
    for i, row in E_DT[E_DT['Insert']=='Yes'].iterrows():
        start_id = row["ID1"]
        end_id = row["ID2"]
        length = row.geometry.length
        if (all_points.loc[row['ID1'], 'Type'] == 'Load') & (all_points.loc[row['ID2'], 'Type'] == 'Load'):
            G_new.add_edge(start_id, end_id, length=length, weight=length)
        else:
            G_new.add_edge(start_id, end_id, length=length, weight=length*0.5)

    terminal_nodes = all_points.index[all_points['Type']=='Load'].to_list()
    terminal_nodes.append(0)
    root = 0

    # Build Steiner tree
    if len(list(nx.connected_components(G_new))) > 1:
        print("WARNING: Graph is disconnected")
        return None

    steiner_subgraph = steiner_tree(G_new, terminal_nodes, weight="weight")
    steiner_tree_edges = []
    start_list = []
    end_list = []
    for edge in steiner_subgraph.edges:
        start = all_points.loc[edge[0], 'geometry']
        end = all_points.loc[edge[1], 'geometry']
        line = LineString([start, end])
        steiner_tree_edges.append(line)
        start_list.append(edge[0])
        end_list.append(edge[1])
    steiner_gdf = gpd.GeoDataFrame({'start_id':start_list, 'end_id':end_list}, geometry=steiner_tree_edges, crs=streets.crs)
    steiner_gdf['length'] = steiner_gdf.geometry.length
    steiner_gdf.to_file(str(output_dir / "steiner_treeNEW.gpkg"), driver='GPKG')

    # Initialize node attributes
    path_to_root = calculate_edges_to_root(steiner_subgraph, root)
    for node in steiner_subgraph.nodes:
        steiner_subgraph.nodes[node]['distance'] = 0
        steiner_subgraph.nodes[node]['momentum'] = 0
        steiner_subgraph.nodes[node]['Load'] = 0
        if all_points.loc[node, 'Type'] == 'Load':
            steiner_subgraph.nodes[node]['Load'] = all_points.loc[node, 'P [kW]']
    
    for edge in steiner_subgraph.edges:
        matches = steiner_gdf.loc[steiner_gdf['start_id']==edge[0]]
        if len(matches) > 0:
            steiner_subgraph.edges[edge]['length'] = matches.iloc[0]['length']
        else:
            steiner_subgraph.edges[edge]['length'] = 0

    terminal_nodes_characteristics = characterize(path_to_root, steiner_subgraph)
    for key, value in terminal_nodes_characteristics.items():
        steiner_subgraph.nodes[key]['distance'] = value[1]
        steiner_subgraph.nodes[key]['momentum'] = value[2]

    # Cluster into feeders
    clusters = recursive_partition_alek(steiner_subgraph, n_feeders)
    print("Clusters:", clusters)
    for i in range(n_feeders):
        all_points.loc[list(clusters[i]), 'Cluster'] = i
    all_points.to_file(str(output_dir / "clusters.gpkg"), driver='GPKG')

    # Build feeders
    all_feeders_gdf = gpd.GeoDataFrame()
    for feeder_id in all_points.Cluster.unique():
        try:
            int(feeder_id)
            feeder_loads = all_points.index[all_points['Cluster']==feeder_id].to_list()
            terminal_nodes_feeder = all_points.index[(all_points.index.isin(feeder_loads)) & (all_points['Type']=='Load')].to_list()
            terminal_nodes_feeder.append(root)
            feeder = steiner_tree(steiner_subgraph, terminal_nodes_feeder, weight="weight")
            feeder_gdf = feeder_to_lines(feeder, terminal_nodes_feeder, all_points)
            feeder_gdf['Feeder'] = feeder_id
            all_feeders_gdf = pd.concat([all_feeders_gdf, feeder_gdf], ignore_index=True)
        except Exception as e:
            print(f'Error in feeder {feeder_id}: {e}')
    
    all_feeders_gdf = gpd.GeoDataFrame(all_feeders_gdf, geometry='geometry', crs=streets.crs)
    all_feeders_gdf.reset_index(inplace=True, drop=True)
    
    # Initial line types
    breakers_df = define_breakers()
    all_feeders_characterized = set_initial_line_types(all_feeders_gdf, all_points, root, CF)
    all_feeders_characterized['length'] = all_feeders_characterized.geometry.length
    all_feeders_characterized_copy = all_feeders_characterized.copy()
    all_feeders_characterized_copy.to_file(str(output_dir / "feeders_before.gpkg"), driver='GPKG')

    # Convergence loop
    v_min_progression = []
    iteration_log = []
    pf_check = False
    Vmin = 0.8
    
    while True:
        try:
            pf_check, bus_Vmin, feeder_Vmin, Vmin, _res_bus = run_powerflow(all_feeders_characterized, root, all_points, Vm_min, CF=CF, run_sc=True)
        except Exception as e:
            print(f'Power flow cant converge: {e}')
            try:
                pf_check, bus_Vmin, feeder_Vmin, Vmin, _res_bus = run_powerflow(all_feeders_characterized, root, all_points, Vm_min, CF=0.1, run_sc=False)
            except:
                pf_check = False
                Vmin = 0.8
        
        v_min_progression.append(Vmin)
        
        if not pf_check:
            try:
                G_feeder = nx.from_pandas_edgelist(all_feeders_characterized[all_feeders_characterized['Feeder']==feeder_Vmin], source='start_id', target='end_ids', edge_attr=True)
                path_to_busbar = nx.shortest_path(G_feeder, source=root, target=bus_Vmin)
                lines = []
                lines_order = []
                lines_deltaP = []
                for n in range(len(path_to_busbar)-1):
                    node1 = path_to_busbar[n]
                    node2 = path_to_busbar[n+1]
                    print(path_to_busbar[n], path_to_busbar[n+1])
                    line = all_feeders_characterized.loc[all_feeders_characterized['start_id'].isin([node1,node2]) & all_feeders_characterized['end_ids'].isin([node1,node2])]
                    if len(line) == 0:
                        continue
                    line_order = line['Conductor_order'].values[0]
                    line_Pnom = line['Conductor_Pnom'].values[0]
                    actual_power = line['P [kW]'].values[0]
                    delta_P = line_Pnom - actual_power
                    lines.append(line.index[0])
                    lines_order.append(line_order)
                    lines_deltaP.append(delta_P)
                
                candidate_lines = [i for i in range(1, len(lines_order)) if lines_order[i] < lines_order[i - 1]]
                if len(lines_order) > 0 and lines_order[0] < types_df.index.max():
                    candidate_lines.insert(0, 0)
                
                if len(candidate_lines) == 0:
                    print('The problem has no valid solution and there is no convergence; increase number of feeders')
                    break
                else:
                    deltas = [lines_deltaP[i] for i in candidate_lines]
                    selected_line_idx = candidate_lines[deltas.index(min(deltas))]
                    selected_line_index = lines[selected_line_idx]
                    line_to_upgrade = all_feeders_characterized.loc[[selected_line_index]]
                    from_cond = line_to_upgrade['Conductor'].values[0]
                    upgraded_conductor_order = line_to_upgrade['Conductor_order'].values[0] + 1
                    upgraded_conductor = types_df.loc[upgraded_conductor_order, 'Name']
                    upgraded_conductor_Pnom = types_df.loc[upgraded_conductor_order, 'Inom'] * 0.38 * 1.73
                    print(f"""This iteration of the algorithm decided to update the conductor between nodes {line_to_upgrade['start_id'].values[0]}
                          and {line_to_upgrade['end_ids'].values[0]} from {from_cond} to {upgraded_conductor}. """)
                    all_feeders_characterized.loc[selected_line_index, 'Conductor'] = upgraded_conductor
                    all_feeders_characterized.loc[selected_line_index, 'Conductor_order'] = upgraded_conductor_order
                    all_feeders_characterized.loc[selected_line_index, 'Conductor_Pnom'] = upgraded_conductor_Pnom
                    iteration_log.append({
                        "iteration": len(v_min_progression),
                        "Vmin": float(Vmin),
                        "line_upgraded": f"{line_to_upgrade['start_id'].values[0]}-{line_to_upgrade['end_ids'].values[0]}",
                        "from_conductor": from_cond,
                        "to_conductor": upgraded_conductor
                    })
            except Exception as e:
                print(f'Error in conductor upgrade: {e}')
                break
        else:
            print(f"Algorithm converged with minimum voltage equal to {Vmin}")
            break

    all_feeders_characterized.to_file(str(output_dir / "feeders.gpkg"), driver='GPKG')

    # Compute trafo size
    trafo_size_minimum = all_feeders_characterized.loc[
        (all_feeders_characterized['start_id'] == root) | (all_feeders_characterized['end_ids'] == root),
        'I [A]'
    ].sum() * 0.7 * 0.38 * 1.73 / 0.8

    return {
        "all_points": str(output_dir / "all_points.gpkg"),
        "E_DT": str(output_dir / "E_DT.gpkg"),
        "steiner": str(output_dir / "steiner_treeNEW.gpkg"),
        "clusters": str(output_dir / "clusters.gpkg"),
        "feeders": str(output_dir / "feeders.gpkg"),
        "feeders_before": str(output_dir / "feeders_before.gpkg"),
        "fixed_roads": str(output_dir / "fixed_roads.gpkg"),
        "points": str(output_dir / "points.gpkg"),
        "Vmin": float(Vmin),
        "total_length_m": float(all_feeders_characterized['length'].sum()),
        "conductor_distribution": {k: float(v) for k, v in all_feeders_characterized.groupby('Conductor')['length'].sum().to_dict().items()},
        "n_iterations": len(v_min_progression),
        "v_min_progression": [float(x) for x in v_min_progression],
        "trafo_size_kVA": float(trafo_size_minimum),
        "converged": bool(pf_check),
        "iteration_log": iteration_log,
        "crs_used": target_crs,
    }


if __name__ == "__main__":
    # Relative paths: DATA = project root/data, OUTPUT = code/outputs/
    DATA = Path(__file__).resolve().parent.parent / "data"
    OUTPUT = Path(__file__).resolve().parent / "outputs"
    OUTPUT.mkdir(exist_ok=True)
    result = run_pipeline(DATA, OUTPUT, n_feeders=5, CF=0.6, Vm_min=0.95)
    if result:
        print(json.dumps({k: v for k, v in result.items() if not isinstance(v, list) or len(v) < 10}, indent=2, default=str))
