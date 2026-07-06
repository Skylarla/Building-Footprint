"""
Stage 3 - Merge overlapping polygon fragments.

Only polygons that actually overlap each other are merged; standalone polygons
are left untouched. Overlapping polygons are clustered with a union-find
structure, each cluster is dissolved into one shape, lightly simplified to
remove jaggedness, and tiny leftover slivers are dropped.

Input:  a building-footprint layer in a File Geodatabase
Output: a cleaned feature class in the same GDB (falls back to a shapefile if
        the GDB write fails)

Environment: standalone Python with geopandas / shapely (OpenFileGDB driver).
"""

import os

import geopandas as gpd
from shapely.ops import unary_union
from shapely.geometry import Polygon, MultiPolygon

# ============================= CONFIG =============================
GDB_PATH = r"C:\path\to\Building_footprint.gdb"
INPUT_LAYER = "Final_Buildings_Regularized"    # output of Stage 2
OUTPUT_LAYER = "building_footprint_cleaned"     # -> input of Stage 4

SIMPLIFY_TOLERANCE = 0.5   # simplification applied only to merged polygons
MIN_AREA = 5.0             # drop merged fragments smaller than this
OVERLAP_THRESHOLD = 0.0    # overlap test; 0 means any touch counts,
                           # raise it (e.g. 0.01) to be stricter
# =================================================================


def clean_overlapping_only(gdb_path, input_layer, output_layer,
                           simplify_tol=0.5, min_area=5.0, overlap_thresh=0.0):

    # 1. Read the layer.
    print(f"Reading: {input_layer}")
    gdf = gpd.read_file(gdb_path, layer=input_layer)
    print(f"  Original count: {len(gdf)}")
    original_crs = gdf.crs

    # Drop invalid geometries.
    gdf = gdf[gdf.geometry.notna() & gdf.geometry.is_valid].reset_index(drop=True)

    # 2. Use a spatial index to find which polygons overlap which.
    print("Detecting overlaps...")
    sindex = gdf.sindex

    # Assign each polygon a group id; overlapping ones share a group.
    # Clustering is done with a union-find (disjoint set) structure.
    parent = list(range(len(gdf)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    # For each polygon, query its neighbors and check for real overlap.
    for i, geom in enumerate(gdf.geometry):
        # Candidate neighbors from the spatial index (bbox intersection).
        candidates = list(sindex.intersection(geom.bounds))
        for j in candidates:
            if j <= i:
                continue
            other = gdf.geometry.iloc[j]
            # Confirm a real overlap, not just touching boundaries.
            if geom.intersects(other):
                inter = geom.intersection(other)
                if inter.area > overlap_thresh:
                    union(i, j)

    # 3. Group polygons by cluster root.
    groups = {}
    for i in range(len(gdf)):
        root = find(i)
        groups.setdefault(root, []).append(i)

    overlap_groups = {k: v for k, v in groups.items() if len(v) > 1}
    single_groups = {k: v for k, v in groups.items() if len(v) == 1}

    print(f"  Standalone polygons (unchanged): {len(single_groups)}")
    print(f"  Overlapping groups (to merge): {len(overlap_groups)}, "
          f"covering {sum(len(v) for v in overlap_groups.values())} fragments")

    # 4. Keep standalone polygons as-is; merge the overlapping ones.
    output_rows = []

    # 4a. Standalone polygons keep all their attributes.
    for idxs in single_groups.values():
        row = gdf.iloc[idxs[0]].to_dict()
        row["source"] = "original"
        output_rows.append(row)

    # 4b. Merge each overlapping group.
    for group_idxs in overlap_groups.values():
        geoms = [gdf.geometry.iloc[i] for i in group_idxs]
        merged = unary_union(geoms)

        # The result can still be a MultiPolygon in edge cases.
        if isinstance(merged, Polygon):
            merged_list = [merged]
        elif isinstance(merged, MultiPolygon):
            merged_list = list(merged.geoms)
        else:
            merged_list = []

        for poly in merged_list:
            # Simplify to remove jagged edges.
            poly = poly.simplify(simplify_tol, preserve_topology=True)
            if poly.is_empty or not poly.is_valid or poly.area < min_area:
                continue
            # Use the first fragment's attributes as the representative record.
            row = gdf.iloc[group_idxs[0]].to_dict()
            row["geometry"] = poly
            row["source"] = "merged"
            output_rows.append(row)

    # 5. Build the output GeoDataFrame.
    out_gdf = gpd.GeoDataFrame(output_rows, crs=original_crs, geometry="geometry")
    print(f"  Final polygon count: {len(out_gdf)}")

    # 6. Write the result.
    print(f"Writing: {output_layer}")
    try:
        out_gdf.to_file(gdb_path, layer=output_layer, driver="OpenFileGDB")
        print("Written to GDB successfully")
    except Exception as e:
        print(f"GDB write failed: {e}")
        fallback = os.path.join(os.path.dirname(gdb_path), f"{output_layer}.shp")
        out_gdf.to_file(fallback, driver="ESRI Shapefile")
        print(f"Written to shapefile instead: {fallback}")

    return out_gdf


if __name__ == "__main__":
    clean_overlapping_only(
        gdb_path=GDB_PATH,
        input_layer=INPUT_LAYER,
        output_layer=OUTPUT_LAYER,
        simplify_tol=SIMPLIFY_TOLERANCE,
        min_area=MIN_AREA,
        overlap_thresh=OVERLAP_THRESHOLD,
    )
    print("\nDone.")
