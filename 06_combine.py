"""
Stage 6 - Combine Beta with the non-overlapping additions, then verify.

Starts from the Beta layer as the base, then appends only the polygons from
diff_added that do NOT intersect Beta (so nothing already covered gets
duplicated). Ends with verification on the combined result: attribute
(nfirscd) retention and an overlap count.

Output: Buildings_Combined

Note: the overlap check here is expected to still find overlaps - those are
resolved in the next stage (07_resolve_self_overlaps.py).

Environment: ArcGIS Pro Python (arcpy). Assumes arcpy.env.workspace is set to
the target GDB, or run inside an ArcGIS Pro project pointed at it.
"""

import arcpy

arcpy.env.overwriteOutput = True

# Step 1: copy Beta as the base.
arcpy.management.CopyFeatures(
    "Building_Footprints_Beta",
    "Buildings_Combined",
)

# Step 2: find polygons in diff_added that do NOT intersect Beta.
arcpy.management.MakeFeatureLayer("diff_added", "diff_added_lyr")

# Select the parts that intersect Beta.
arcpy.management.SelectLayerByLocation(
    in_layer="diff_added_lyr",
    overlap_type="INTERSECT",
    select_features="Building_Footprints_Beta",
    selection_type="NEW_SELECTION",
)

# Invert -> the non-intersecting parts.
arcpy.management.SelectLayerByAttribute(
    in_layer_or_view="diff_added_lyr",
    selection_type="SWITCH_SELECTION",
)

selected_count = arcpy.management.GetCount("diff_added_lyr")[0]
print(f"diff_added polygons not intersecting Beta: {selected_count}")

# Step 3: append these non-overlapping additions to the combined layer.
arcpy.management.Append(
    inputs="diff_added_lyr",   # only the selected features are appended
    target="Buildings_Combined",
    schema_type="NO_TEST",
)

# Step 4: verify counts.
final_count = arcpy.management.GetCount("Buildings_Combined")[0]
beta_count = arcpy.management.GetCount("Building_Footprints_Beta")[0]
print(f"Beta count: {beta_count}")
print(f"Final combined count: {final_count}")
print(f"Added from diff_added: {int(final_count) - int(beta_count)}")

# Step 5: verify attribute retention (Beta's nfirscd values should survive).
fields = [f.name for f in arcpy.ListFields("Buildings_Combined")]
print("nfirscd present:", "nfirscd" in fields)

with arcpy.da.SearchCursor("Buildings_Combined", ["nfirscd"]) as cursor:
    has_nfirscd = sum(1 for row in cursor if row[0] is not None)
print(f"Polygons with an nfirscd value: {has_nfirscd} (expected ~{beta_count})")

# Step 6: overlap check. Overlaps are expected here and are resolved in stage 07.
arcpy.analysis.CountOverlappingFeatures(
    in_features="Buildings_Combined",
    out_feature_class="Buildings_Overlap_Check",
    min_overlap_count=2,
)
overlap_count = arcpy.management.GetCount("Buildings_Overlap_Check")[0]
print(f"Remaining overlap areas (resolved in stage 07): {overlap_count}")
