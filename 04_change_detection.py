"""
Stage 4 - Change detection between two layers.

Compares the cleaned layer against a reference ("beta") layer and reports the
differences:
  - added:   polygons in cleaned that have no match in beta (extras)
  - missing: polygons in beta that have no match in cleaned (gaps)
Matched polygons are not written out.

Matching uses Intersection-over-Union (IoU); a pair counts as "the same
building" once its IoU clears the threshold.

Writes two new layers to the same GDB.

Environment: standalone Python with geopandas / fiona (OpenFileGDB driver).
"""

import geopandas as gpd
import fiona

# ============================= CONFIG =============================
GDB_PATH = r"C:\path\to\Building_footprint.gdb"
LAYER_CLEANED = "building_footprint_cleaned"
LAYER_BETA = "Building_Footprints_Beta"

OUTPUT_ADDED = "diff_added"      # extras present in cleaned
OUTPUT_MISSING = "diff_missing"  # gaps present in beta but not cleaned

# Matching parameters.
IOU_THRESHOLD = 0.3     # IoU above this counts as a match (not reported).
                        # 0.3 is loose, 0.5 stricter, 0.1 very loose.
MIN_AREA = 5.0          # ignore tiny difference slivers (boundary jitter)
# =================================================================


def compute_iou(g1, g2):
    """Return the Intersection-over-Union of two geometries."""
    if not g1.intersects(g2):
        return 0.0
    inter = g1.intersection(g2).area
    union = g1.area + g2.area - inter
    if union <= 0:
        return 0.0
    return inter / union


def find_differences(gdb_path, layer_a, layer_b, iou_thresh=0.3, min_area=5.0):
    """
    Find polygons in A that have no matching building in B.
    Returns the unmatched polygons from A as a GeoDataFrame.
    """
    print(f"\nComparing: {layer_a}  vs  {layer_b}")

    gdf_a = gpd.read_file(gdb_path, layer=layer_a)
    gdf_b = gpd.read_file(gdb_path, layer=layer_b)

    # Make sure both layers share a coordinate system.
    if gdf_a.crs != gdf_b.crs:
        print(f"  CRS mismatch; reprojecting B to A's CRS ({gdf_a.crs})")
        gdf_b = gdf_b.to_crs(gdf_a.crs)

    # Drop invalid geometries.
    gdf_a = gdf_a[gdf_a.geometry.notna() & gdf_a.geometry.is_valid].reset_index(drop=True)
    gdf_b = gdf_b[gdf_b.geometry.notna() & gdf_b.geometry.is_valid].reset_index(drop=True)

    print(f"  A count: {len(gdf_a)}, B count: {len(gdf_b)}")

    # Build a spatial index on B.
    sindex_b = gdf_b.sindex

    unmatched_rows = []

    for i, geom_a in enumerate(gdf_a.geometry):
        if geom_a.area < min_area:
            continue

        # Candidates in B (bounding-box intersection).
        candidates = list(sindex_b.intersection(geom_a.bounds))

        best_iou = 0.0
        for j in candidates:
            geom_b = gdf_b.geometry.iloc[j]
            iou = compute_iou(geom_a, geom_b)
            if iou > best_iou:
                best_iou = iou
                if best_iou >= iou_thresh:
                    break  # good enough, stop searching

        # No polygon in B matched -> this is a difference.
        if best_iou < iou_thresh:
            row = gdf_a.iloc[i].to_dict()
            row["best_iou"] = round(best_iou, 3)
            unmatched_rows.append(row)

    print(f"  Unmatched (differences): {len(unmatched_rows)}")

    if len(unmatched_rows) == 0:
        return gpd.GeoDataFrame(geometry=[], crs=gdf_a.crs)

    return gpd.GeoDataFrame(unmatched_rows, crs=gdf_a.crs, geometry="geometry")


def write_to_gdb(gdf, gdb_path, layer_name):
    """Write to the GDB, overwriting the layer if it already exists."""
    if len(gdf) == 0:
        print(f"  {layer_name}: nothing to write, skipping")
        return

    # Remove the old layer if present.
    try:
        existing = fiona.listlayers(gdb_path)
        if layer_name in existing:
            print(f"  Removing old layer: {layer_name}")
            fiona.remove(gdb_path, layer=layer_name)
    except Exception as e:
        print(f"  Note while checking old layers: {e}")

    gdf.to_file(gdb_path, layer=layer_name, driver="OpenFileGDB")
    print(f"  Written: {layer_name} ({len(gdf)} features)")


if __name__ == "__main__":
    # 1. In cleaned but not in beta -> added (extras).
    added = find_differences(
        GDB_PATH, LAYER_CLEANED, LAYER_BETA,
        iou_thresh=IOU_THRESHOLD, min_area=MIN_AREA,
    )
    write_to_gdb(added, GDB_PATH, OUTPUT_ADDED)

    # 2. In beta but not in cleaned -> missing (gaps).
    missing = find_differences(
        GDB_PATH, LAYER_BETA, LAYER_CLEANED,
        iou_thresh=IOU_THRESHOLD, min_area=MIN_AREA,
    )
    write_to_gdb(missing, GDB_PATH, OUTPUT_MISSING)

    print("\nAll done.")
    print(f"  Extras (in cleaned, not beta): {OUTPUT_ADDED}")
    print(f"  Gaps (in beta, not cleaned):   {OUTPUT_MISSING}")
