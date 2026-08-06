import networkx as nx
import matplotlib.pyplot as plt
from rdflib import Graph, Literal, RDF, Namespace, URIRef, XSD
from pyshacl import validate
import copy
import eppy
from eppy.modeleditor import IDF
import itertools
import ast
import ifcdiff
import ifcopenshell
import json
from collections import Counter

classmapping = {
    "IfcWall":"Wall",
    "IfcSpace":"Space",
    "IfcAirTerminal":"AirTerminal",
    "IfcDuctSegment":"Duct",
    "IfcDuctFitting":"Duct",
    "IfcDoor": "Door",
    "IfcAHU":"AHU",
    "IfcVAV":"VAV"
}




def find_heatpath(KG):
    all_tz_paths = []

    TZs = [node for node in KG.nodes() if KG.nodes()[node]["class_name"] in ["htkg:ThermalZone","htkg:Environment"]]
    for (tz1,tz2) in list(itertools.combinations(TZs,2)):
        #if "Environment" in (tz1,tz2):
        #    continue
        paths = list(nx.all_simple_paths(KG, source=tz1, target=tz2))
        for item in paths:
            if len(item)>5:
                continue
            all_tz_paths.append({"zones":(tz1,tz2),"path":item})
    #all_tz_paths = [path for path in all_tz_paths if "Environment" not in path]
    ALL_Paths = {}
    for item in all_tz_paths:
        path = item["path"]
        zones = item["zones"]
        if "Environment" not in list(zones) and (KG.nodes[path[1]]["class_name"]!="htkg:Space" or KG.nodes[path[2]]["class_name"]!="htkg:Wall" or KG.nodes[path[3]]["class_name"]!="htkg:Space"):
            continue
        if str(item["zones"]) not in list(ALL_Paths.keys()):
            ALL_Paths[str(item["zones"])] = [item["path"]]
        else:
            ALL_Paths[str(item["zones"])].append(item["path"])

    return ALL_Paths

def interpret_change(bimChange,HTKG,instmapping):
    KG = HTKG.KG
    intpChanges = []
    bimChange = [item for item in bimChange if type(item[1])==list or item[1]["class"] not in ["Door","Window"]]
    bimChange = [item for item in bimChange if type(item[1])==dict or (type(item[1])==list and item[1][0] not in HTKG.return_air_list and item[1][1] not in HTKG.return_air_list)]

    for change in bimChange:
        if type(change[1]) is list:
            continue
        intpChanges.append(change)


    old_heatpaths,new_heatpaths,newKG,rel_changes = generate_paths(bimChange,KG,instmapping)

    for change in bimChange:
        if type(change[1]) is list:
            if change[1][0] in instmapping.keys():
                change[1][0] = instmapping[change[1][0]]
            if change[1][1] in instmapping.keys():
                change[1][1] = instmapping[change[1][1]]
            continue
        else:
            if change[1]["name"] in instmapping.keys():
                change[1]["name"] = instmapping[change[1]["name"]]



    tzs  = [node for node in newKG.nodes if newKG.nodes[node]["class_name"]=="htkg:ThermalZone"]
    #delete
    for old_tzs,old_path in old_heatpaths.items():
        deletedpaths = []
        if old_tzs in new_heatpaths.keys():
            new_path = new_heatpaths[old_tzs]
            same = Counter(tuple(sorted(child)) for child in old_path) == \
                   Counter(tuple(sorted(child)) for child in new_path)
            if same:
                continue

            different_paths = [path for path in old_path if path not in new_path]
            old_tzs = ast.literal_eval(old_tzs)
            for change in bimChange:
                isexist = False
                for item in different_paths:
                    if  (type(change[1]) is dict) and change[1]["class"] == "Wall" and change[1]["name"] in item:
                        isexist = True
                if change[0]=="DEL" and isexist:
                        t1,t2 = list(old_tzs)
                        t1_sps, t2_sps = KG.nodes[t1]["SP"], KG.nodes[t2]["SP"]
                        mergedth = old_tzs[0]+old_tzs[1]
                        if len(t1_sps) ==1 and len(t2_sps) ==1 :
                            for th in tzs:
                                if t1_sps[0] in newKG.nodes[th]["SP"] and t2_sps[0] in newKG.nodes[th]["SP"]:
                                    mergedth = th
                            if not (old_tzs[0] in tzs and old_tzs[1] in tzs):
                                intpChanges.append(["MEG",list(old_tzs),mergedth])
                        else:
                            mg_thz1,mg_thz2 = old_tzs
                            if len(t1_sps) ==1 and len(t2_sps) >1:
                                mg_thz1 = old_tzs[0]
                                mg_thz2 = old_tzs[1]+"_"+different_paths[0][-2]
                                for th in tzs:
                                    if different_paths[0][-2] in newKG.nodes[th]["SP"]:
                                        mergedth = th
                            if len(t1_sps) >1 and len(t2_sps) ==1:
                                mg_thz1 = old_tzs[0]+"_"+different_paths[0][1]
                                mg_thz2 = old_tzs[1]
                                for th in tzs:
                                    if different_paths[0][1] in newKG.nodes[th]["SP"]:
                                        mergedth = th
                            if "Environment" in old_tzs:
                                t1,t2 = "Environment",old_tzs[1]
                                if t1!=old_tzs[0]:
                                    t1,t2 = old_tzs[1], old_tzs[0]
                                if len( KG.nodes[t2]["SP"])>1:
                                    mg_thz1=t1
                                    mg_thz2 = t2+"_"+different_paths[0][1]
                                mergedth = t1

                            intpChanges.append(["MEG",[mg_thz1,mg_thz2],mergedth])
                        
        else:
            deletedpaths.append({"zones":old_tzs,"path":old_path})
            old_tzs = ast.literal_eval(old_tzs)
            for change in bimChange:
                isexist = False
                for item in old_path:
                    if (type(change[1]) is dict) and  change[1]["class"] == "Wall" and change[1]["name"] in item:
                        isexist = True
                if change[0]=="DEL" and isexist:
                        t1,t2 = list(old_tzs)
                        t1_sps, t2_sps = KG.nodes[t1]["SP"], KG.nodes[t2]["SP"]
                        mergedth = old_tzs[0]+old_tzs[1]
                        if len(t1_sps) ==1 and len(t2_sps) ==1 :
                            for th in tzs:
                                if t1_sps[0] in newKG.nodes[th]["SP"] and t2_sps[0] in newKG.nodes[th]["SP"]:
                                    mergedth = th
                            if not (old_tzs[0] in tzs and old_tzs[1] in tzs):
                                intpChanges.append(["MEG",list(old_tzs),mergedth])
                        else:
                            mg_thz1,mg_thz2 = old_tzs
                            if len(t1_sps) ==1 and len(t2_sps) >1:
                                mg_thz1 = old_tzs[0]
                                mg_thz2 = old_tzs[1]+"_"+old_path[0][-2]
                                for th in tzs:
                                    if old_path[0][-2] in newKG.nodes[th]["SP"]:
                                        mergedth = th
                            if len(t1_sps) >1 and len(t2_sps) ==1:
                                mg_thz1 = old_tzs[0]+"_"+old_path[0][1]
                                mg_thz2 = old_tzs[1]
                                for th in tzs:
                                    if old_path[0][1] in newKG.nodes[th]["SP"]:
                                        mergedth = th
                            intpChanges.append(["MEG",[mg_thz1,mg_thz2],mergedth])
                        

    #add
    for new_tzs,new_path in new_heatpaths.items():
        if new_tzs in old_heatpaths.keys():
            continue
        new_tzs = ast.literal_eval(new_tzs)
        for change in bimChange:
            if change[0] =="ADD" and (type(change[1]) is dict) and (change[1]["name"] in new_path[0]):
                tz0= new_tzs[0]
                if tz0 not in KG.nodes():
                    tz0=new_tzs[1]
                for item in intpChanges:
                    if item[0]=="ADD" and item[1]["class"] == "Wall":
                        #neighbors = list(newKG.neighbors(item[1]["name"]))
                        #connected_tzs = []
                        connected_sps = [item for item in newKG.neighbors(item[1]["name"]) if newKG.nodes()[item]["class_name"]=="htkg:Space"]
                        #for room in neighbors:
                            #thz = [item for item in newKG.neighbors(room) if newKG.nodes()[item]["class_name"]=="htkg:ThermalZone"]
                            #connected_tzs.append(thz[0])
                        tz0_sps = newKG.nodes[tz0]["SP"]
                        spl_sp = list(set(connected_sps) & set(tz0_sps))
                        if len(spl_sp)==1:
                            t0=tz0+"_"+spl_sp[0]
                            t1 = new_tzs[1]
                            if t1 == tz0: t1 = new_tzs[0]
                            intpChanges.append(["SPL",t0,[t0,t1]])
                        else:
                            print("wrong SPL ",spl_sp)

    #modify

    intpChanges += rel_changes
    unique_intepChange_list = []
    for item in intpChanges:
        if item not in unique_intepChange_list:
            unique_intepChange_list.append(item)

    for change in unique_intepChange_list:
        if type(change[1])==dict:
            bim_compt_name = change[1]["name"]
            if bim_compt_name in instmapping.keys():
                bem_compt_name = instmapping[bim_compt_name]
                change[1]["name"] = bem_compt_name
        #intpChanges.append(change)
    return unique_intepChange_list,newKG

def generate_paths(bimChange,KG,instmapping):
    update_tzs(KG)
    newKG = copy.deepcopy(KG)
    for change in bimChange:
        action = change[0]
        if action == "ADD":
            action,compt = change[0],change[1]
            if type(compt) is list:
                for i in range(2):
                    if compt[i] in instmapping.keys():
                        compt[i] = instmapping[compt[i]]
                newKG.add_edge(compt[0],compt[1])
            else:
                newKG.add_node(compt["name"])
                # node classes in the HTKG carry the htkg: namespace; the raw
                # classmapping label (compt["class"]) stays unchanged for output.
                newKG.nodes[compt["name"]]["class_name"] ="htkg:"+compt["class"]
                if compt["class"]=="Space":
                    # newthermalzone = "thermalzone"+compt["name"]
                    # newKG.add_node(newthermalzone)
                    # newKG.nodes[newthermalzone]["class_name"] ="ThermalZone"
                    # newKG.add_edge(compt["name"],newthermalzone)
                    newKG.nodes[compt["name"]]["VAV"] =[]
                    newKG.nodes[compt["name"]]["TZ"] = None

        elif action == "DEL":
            action,compt = change[0],change[1]
            
            if type(compt) is list:
                try:
                    for i in range(2):
                        if compt[i] in instmapping.keys():
                            compt[i] = instmapping[compt[i]]
                    newKG.remove_edge(compt[0],compt[1])
                except:
                    pass
            else:
                if compt["name"] in instmapping.keys():
                    compt_in_kg = instmapping[compt["name"]]
                else:
                    compt_in_kg = compt["name"]
                newKG.remove_node(compt_in_kg)
        elif action == "MOD":
            action,compt,att = change[0],change[1],change[1]
            nx.set_node_attributes(newKG, {compt["name"]:att})

    paths_old = find_heatpath(KG)

    rel_changes = update_tzs(newKG)
    paths_new = find_heatpath(newKG)

    return paths_old,paths_new,newKG,rel_changes

def enrich_BIMchange(old_file,new_file):
    oldifc = ifcopenshell.open(old_file)
    newifc = ifcopenshell.open(new_file)
    ifc_diff = ifcdiff.IfcDiff(oldifc, newifc,"")
    ifc_diff.diff()

    change_og = ifc_diff.get_result()
    enriched_changes = []
    for item in change_og["ADD"]:
        entity = newifc.by_guid(item)
        entity_info = entity.get_info()
        try:
            compt = {
                "name":entity_info["GlobalId"],
                "class":classmapping[entity_info["type"]]
            }
            if compt["class"] not in ["Duct"]:
                enriched_changes.append(["ADD",compt])
        except:
            print("Not added: "+item)

    for item in change_og["DEL"]:
        entity = oldifc.by_guid(item)
        entity_info = entity.get_info()
        compt = {
            "name":entity_info["GlobalId"],
            "class":classmapping[entity_info["type"]]
        }
        if compt["class"] not in ["Duct"]:
            enriched_changes.append(["DEL",compt])

    for key,value in change_og["MOD"].items():
        entity = oldifc.by_guid(key)
        entity_info = entity.get_info()
        compt = {
            "name":entity_info["GlobalId"],
            "class":classmapping[entity_info["type"]],
            "att":value
        }
        if compt["class"] not in ["Duct"]:
            enriched_changes.append(["MOD",compt])


    oldgraph = get_IFC_graph(oldifc)
    newgraph = get_IFC_graph(newifc)

    compts=[item for item in enriched_changes if type(item[1])==dict]
    for act,item in compts:
        if type(item) is dict and item["class"] in ["Door","Window"]:
            continue
        item = item["name"]
        if item not in list(oldgraph.nodes()) and item in list(newgraph.nodes()):
            neighbers = [["ADD",[item,neg]] for neg in list(newgraph.neighbors(item))]
            enriched_changes=enriched_changes+neighbers
        elif act=="DEL":
            neighbers = [["DEL",[item,neg]] for neg in list(oldgraph.neighbors(item))]
            enriched_changes=enriched_changes+neighbers
        elif item in list(oldgraph.nodes()) and item in list(newgraph.nodes()):
            neg_old = list(oldgraph.neighbors(item))
            neg_new = list(newgraph.neighbors(item))
            for neg in neg_old:
                if neg not in neg_new:
                    enriched_changes.append(["DEL",[item,neg]])
            for neg in neg_new:
                if neg not in neg_old:
                    enriched_changes.append(["ADD",[item,neg]])

    old_sps = [node for node in oldgraph if oldgraph.nodes[node]["class_name"]=="IfcSpace"]
    new_sps = [node for node in newgraph if newgraph.nodes[node]["class_name"]=="IfcSpace"]
    shared_sps = list(set(old_sps).intersection(new_sps))
    for sp in shared_sps:
        neg_old = list(oldgraph.neighbors(sp))
        neg_new = list(newgraph.neighbors(sp))
        for neg in neg_old:
            if neg not in neg_new:
                enriched_changes.append(["DEL",[sp,neg]])
        for neg in neg_new:
            if neg not in neg_old:
                enriched_changes.append(["ADD",[sp,neg]])


    return enriched_changes,newgraph



def get_IFC_graph(ifc_file):
    #ifc_file = ifcopenshell.open(bim_file)
    # Get all IfcDuctFitting elements
    duct_fittings = ifc_file.by_type("IfcDuctFitting")
    duct_fitting_list = [item.GlobalId for item in duct_fittings]
    duct_fitting_connections = {}
    ducts = ifc_file.by_type("IfcDuctSegment")
    duct_connections = {}

    air_terms = ifc_file.by_type("IfcAirTerminal")
    air_term_list = [item.GlobalId for item in air_terms]
    air_term_connections = {}

    vav_candidates = ifc_file.by_type("IFCBUILDINGELEMENTPROXY")
    vav_list = []
    ahu_list = []
    vav_connections = {}
    ahu_connections = {}
    for item in vav_candidates:
        if "vav" in item.Name.lower() or "variable air volume" in item.Name.lower():
            vav_list.append(item.GlobalId)
            connected_elements = get_connected_components(item,ifc_file)
            vav_connections[item.GlobalId] = [comp.GlobalId for comp in connected_elements]
        elif "ahu" in item.Name.lower() or "air handling unit" in item.Name.lower():
            ahu_list.append(item.GlobalId)
            connected_elements = get_connected_components(item,ifc_file)
            ahu_connections[item.GlobalId] = [comp.GlobalId for comp in connected_elements]
    for duct_fitting in duct_fittings:
        connected_elements = get_connected_components(duct_fitting,ifc_file)
        duct_fitting_connections[duct_fitting.GlobalId] = [comp.GlobalId for comp in connected_elements]

    for duct in ducts:
        connected_elements = get_connected_components(duct,ifc_file)
        duct_connections[duct.GlobalId] = [comp.GlobalId for comp in connected_elements]

    return_air_list = []
    for item in air_term_list+vav_list+ahu_list:
        ele = ifc_file.by_id(item)
        for rel in ifc_file.by_type("IfcRelAssignsToGroup"):
            if ele in rel.RelatedObjects:
                system = rel.RelatingGroup
                if system.is_a("IfcDistributionSystem") and "Return Air" in system.ObjectType:
                    return_air_list.append(item)
    air_term_list = [item for item in air_term_list if item not in return_air_list]
    vav_list = [item for item in vav_list if item not in return_air_list]
    ahu_list = [item for item in ahu_list if item not in return_air_list]
    joints=copy.deepcopy(duct_connections)
    joints.update(duct_fitting_connections)
    joints.update(air_term_connections)
    joints.update(vav_connections)
    joints.update(ahu_connections)
    duct_fitting_list = duct_fitting_connections.keys()

    G=nx.Graph()
    for item,connect in joints.items():
        for comp in connect:
            G.add_edge(item,comp)

    #merge_duct_fittings:
    all_nodes = list(G.nodes())
    for node in all_nodes:
        if node not in duct_fitting_list:
            continue
        neighbors = list(G.neighbors(node))
        for i in range(len(neighbors)):
            for j in range(i + 1, len(neighbors)):  # Avoid self-loops and duplicate edges
                if not G.has_edge(neighbors[i], neighbors[j]):  # Avoid duplicate edges
                    G.add_edge(neighbors[i], neighbors[j])
        G.remove_node(node)

    ifc_g = nx.Graph()

    for ahu_id,ahu_comps in ahu_connections.items():
        connected_vavs = find_end(ahu_id,vav_list,[],G)
        for vav in connected_vavs:
            ifc_g.add_node(ahu_id,label=ahu_id,class_name="IfcAHU")
            ifc_g.add_node(vav,label=vav,class_name="IfcVAV")
            ifc_g.add_edge(ahu_id,vav)
            avoidlist = [comp for comp in connected_vavs if comp!=vav]+ahu_list
            connected_ats = find_end(vav,air_term_list,avoidlist,G)
            for at in connected_ats:
                ifc_g.add_node(at,label=at,class_name="IfcAirTerminal")
                ifc_g.add_edge(vav,at)

    spaces = ifc_file.by_type('IfcSpace')
    for space in spaces:
        space_name = space.GlobalId
        ifc_g.add_node(space_name, class_name="IfcSpace",VAV=[],TZ=None)

        for rel in ifc_file.by_type('IfcRelSpaceBoundary'):
            if space == rel.RelatingSpace:
                element = rel.RelatedBuildingElement
                if element is None:
                    continue
                wall_name = element.GlobalId
                #if element.get_info()["type"] not in ["IfcWallStandardCase","IfcWall","IfcSlab","IfcRoof"]:
                if element.get_info()["type"] not in ["IfcWallStandardCase","IfcWall"]:
                    continue
                class_name = element.get_info()["type"]
                ifc_g.add_node(wall_name,class_name=class_name)
                ifc_g.add_edge(space_name, wall_name)

        #Find HVAC Components
        hvac_types = ["IfcAirTerminal", "IfcFlowTerminal", "IfcFan", "IfcUnitaryEquipment"]
        for rel in space.ContainsElements:
            for elem in rel.RelatedElements:
                class_name = elem.get_info()["type"]
                if class_name in hvac_types:
                    compt_name = elem.GlobalId
                    if compt_name not in ifc_g.nodes() and compt_name not in return_air_list:
                        ifc_g.add_node(compt_name,label=compt_name,class_name="IfcAirTerminal")
                    elif compt_name in return_air_list:
                        continue
                    ifc_g.add_edge(space_name, compt_name)
                    airterm_neigh = [node for node in list(ifc_g.neighbors(compt_name)) if ifc_g.nodes()[node]["class_name"]=="IfcVAV"]
                    ifc_g.nodes()[space_name]["VAV"] = ifc_g.nodes()[space_name]["VAV"]+airterm_neigh
    return ifc_g


def get_connected_components(duct_fitting,ifc_file):
    connected_components = []

    # Step 1: Find all ports of the duct fitting
    for rel_nests in ifc_file.by_type("IfcRelNests"):
        if rel_nests.RelatingObject == duct_fitting:
            for port in rel_nests.RelatedObjects:
                if port.is_a("IfcDistributionPort"):
                    # Step 2: Check what each port is connected to
                    for rel_connects in ifc_file.by_type("IfcRelConnectsPorts"):
                        if rel_connects.RelatingPort == port or rel_connects.RelatedPort == port:
                            connected_port = rel_connects.RelatedPort if rel_connects.RelatingPort == port else rel_connects.RelatingPort

                            # Step 3: Find the element that owns the connected port
                            for rel_nests_2 in ifc_file.by_type("IfcRelNests"):
                                if connected_port in rel_nests_2.RelatedObjects:
                                    connected_element = rel_nests_2.RelatingObject
                                    connected_components.append(connected_element)

    return connected_components


def find_end(cur, targetlist, avoidlist, G):

    if cur not in G:
        raise ValueError(f"Start node {cur!r} is not in the graph.")

    targets = set(targetlist)
    avoid = set(avoidlist)

    visited = set()
    stack = [cur]
    found = []

    while stack:
        node = stack.pop()

        if node in visited:
            continue

        visited.add(node)

        # Do not expand through an avoided node
        if node in avoid:
            continue

        if node in targets:
            found.append(node)

            # Keep this continue if searching should stop at a target.
            continue

        for neighbor in G.neighbors(node):
            if neighbor not in visited:
                stack.append(neighbor)

    return found





def visualize_graph(G1):
    #G1 = nx.Graph()
    #G1.add_edges_from([(1, 2), (2, 3), (3, 4), (4, 1)])
    #G2 = nx.Graph()
    #G2.add_edges_from([(5, 6), (6, 7), (7, 8), (8, 5)])
    #mappings = {1: 5, 2: 6, 3: 7, 4: 8}
    pos1 = nx.spring_layout(G1, k=2, iterations=50)
    for key in pos1:
        pos1[key][0] -= 1.5  # Shift left by 1.5 units


    plt.figure(figsize=(20, 10))
    nx.draw(G1, pos=pos1, with_labels=True, node_color='skyblue', edge_color='black', node_size=700, font_size=15)

    plt.show()
    return 0

def visualize_graph2(g):
    nx_graph = nx.DiGraph()

    for subj, pred, obj in g:
        nx_graph.add_edge(subj, obj, label=pred.split("/")[-1])

    # Draw the graph using NetworkX and Matplotlib
    pos = nx.spring_layout(nx_graph)  # positions for all nodes

    # Draw the nodes and edges
    nx.draw(nx_graph, pos, with_labels=True, node_size=1000, node_color="lightblue", font_size=10, font_weight="bold")

    # Draw edge labels
    edge_labels = {(u, v): d['label'].split('#')[-1] for u, v, d in nx_graph.edges(data=True)}
    nx.draw_networkx_edge_labels(nx_graph, pos, edge_labels=edge_labels)

    # Show the plot
    plt.show()


def update_tzs(KG):
    # Rule 1
    rel_changes = []
    tzs  = [node for node in KG.nodes if KG.nodes[node]["class_name"]=="htkg:ThermalZone"]
    sps  = [node for node in KG.nodes if KG.nodes[node]["class_name"]=="htkg:Space"]
    vavs = [node for node in KG.nodes if KG.nodes[node]["class_name"]=="htkg:VAV"]

    for sp in sps:
        new_vav = []
        for vav in vavs:
            paths = list(nx.all_simple_paths(KG, source=vav, target=sp,cutoff=5))

            for item in paths:
                # "AirDiffuser": existing HTKG air terminals (ontology class);
                # "AirTerminal": nodes added during change interpretation (classmapping)
                if len(item)==3 and KG.nodes[item[1]]["class_name"] in ["htkg:AirDiffuser","htkg:AirTerminal"]:
                    if vav not in new_vav:
                        new_vav.append(vav)
        KG.nodes[sp]["VAV"] = new_vav


        
    for sp in sps:
        vav = KG.nodes[sp]["VAV"]
        thz = KG.nodes[sp]["TZ"]
        if vav ==[]:
            isuncond = False
            if thz =="" or thz == None:
                isuncond = True
            elif "Unconditioned" not in thz:
                isuncond = True
            if isuncond:
                tzs.sort()
                tmp = [itm for itm in tzs if "Unconditioned" in itm]
                tmp.sort()
                if tmp == []:
                    newtz = "Unconditioned 0"
                else:
                    newtz = "Unconditioned "+str(int(tmp[-1].split(" ")[-1])+1)
                if KG.nodes[sp]["TZ"] != "" and KG.nodes[sp]["TZ"] != None:
                    KG.remove_edge(KG.nodes[sp]["TZ"],sp)
                    rel_changes.append(["DEL",[sp,KG.nodes[sp]["TZ"]]])
                KG.nodes[sp]["TZ"]=newtz
                KG.add_node(newtz,label=newtz,class_name="htkg:ThermalZone")
                KG.nodes[newtz].update({"SP":[], "VAV": []})
                KG.nodes[newtz]["SP"].append(sp)
                KG.add_edge(newtz,sp)
                
                rel_changes.append(["ADD",[sp,newtz]])
            continue
        elif thz =="" or thz == None:
            for tz in tzs:
                if set(vav)==set(KG.nodes[tz]["VAV"]):
                    KG.nodes[sp]["TZ"]=tz
                    KG.add_edge(sp,tz)
                    rel_changes.append(["ADD",[sp,tz]])
            continue
        if set(vav)!=set(KG.nodes[thz]["VAV"]):
            i=True
            for tz in tzs:
                if set(vav)==set(KG.nodes[tz]["VAV"]):
                    rel_changes.append(["DEL",[sp,KG.nodes[sp]["TZ"]]])
                    KG.remove_edge(sp,KG.nodes[sp]["TZ"])
                    
                    KG.nodes[sp]["TZ"]=tz
                    KG.add_edge(sp,tz)
                    rel_changes.append(["ADD",[sp,tz]])
                    i=False
            if i:
                tmp = [item for item in tzs if "Thermal Zone" in item]
                newtz = "Thermal Zone "+str(int(tmp[-1].split(" ")[-1])+1)
                rel_changes.append(["DEL",[sp,KG.nodes[sp]["TZ"]]])
                KG.remove_edge(sp,KG.nodes[sp]["TZ"])
                KG.add_node(newtz,label=newtz,class_name="htkg:ThermalZone")
                KG.nodes[newtz].update({"SP":[], "VAV": list(set(vav))})
                KG.nodes[newtz]["SP"].append(sp)
                KG.add_edge(newtz,sp)
                rel_changes.append(["ADD",[sp,newtz]])
                for item in vav:
                    KG.add_edge(newtz,item)
                    KG.nodes[sp]["TZ"]=newtz
    ## update thermal zone
    tzs  = [node for node in KG.nodes if KG.nodes[node]["class_name"]=="htkg:ThermalZone"]
    for tz in tzs:
        KG.nodes[tz].update({"SP":[], "VAV": []})

    for sp in sps:
        thz = KG.nodes[sp]["TZ"]
        if thz =="" or thz is None:continue
        vav = KG.nodes[sp]["VAV"]
        KG.nodes[thz]["SP"].append(sp)
        KG.nodes[thz]["VAV"]+=vav
        KG.nodes[thz]["VAV"] = list(set(KG.nodes[thz]["VAV"]))

    return rel_changes