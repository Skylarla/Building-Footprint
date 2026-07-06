"""
Stage 5 - Filter the "missing" differences.

The diff_missing layer from Stage 4 can contain polygons that actually do
overlap the Beta layer (already covered, false gaps). This selects those,
exports them for the record, then inverts the selection to keep only the
polygons that are genuinely absent from Beta.

Outputs:
  - diff_covered_by_beta:  differences that overlap Beta (already covered)
  - diff_truly_missing:    differences with no overlap in Beta

Environment: ArcGIS Pro Python (arcpy).
"""

import arcpy
import os

# ============================= CONFIG =============================
GDB_PATH = r"C:\path\to\Building_footprint.gdb"
# =================================================================

arcpy.env.workspace = GDB_PATH
arcpy.env.overwriteOutput = True

fc_diff = os.path.join(GDB_PATH, "diff_missing")
fc_building = os.path.join(GDB_PATH, "Building_Footprints_Beta")

lyr_diff = arcpy.management.MakeFeatureLayer(fc_diff, "lyr_diff_temp")

# Select the differences that overlap Beta (already covered, not needed).
arcpy.management.SelectLayerByLocation(
    in_layer=lyr_diff,
    overlap_type="INTERSECT",
    select_features=fc_building,
    selection_type="NEW_SELECTION",
)
count_overlap = int(arcpy.management.GetCount(lyr_diff)[0])
print(f"Overlapping Beta (already covered, removable): {count_overlap}")

# Export the overlapping ones (optional, kept for the record).
arcpy.management.CopyFeatures(lyr_diff, os.path.join(GDB_PATH, "diff_covered_by_beta"))

# Invert the selection -> the ones genuinely missing from Beta.
arcpy.management.SelectLayerByAttribute(
    in_layer_or_view=lyr_diff,
    selection_type="SWITCH_SELECTION",
)
count_truly_missing = int(arcpy.management.GetCount(lyr_diff)[0])
print(f"Truly missing (not in Beta): {count_truly_missing}")

# Export the truly missing ones.
arcpy.management.CopyFeatures(lyr_diff, os.path.join(GDB_PATH, "diff_truly_missing"))
print("Done")
