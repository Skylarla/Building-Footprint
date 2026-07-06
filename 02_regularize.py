"""
Stage 2 - Regularize building footprints.

Detected footprints tend to have jagged, noisy edges. This runs
RegularizeBuildingFootprint (right-angle method) to square them up, in batches
by ObjectID to keep memory usage bounded on large datasets. Footprints smaller
than a minimum area are dropped after regularization.

Environment: ArcGIS Pro Python (arcpy, 3D Analyst extension).
"""

import arcpy
import os
import gc
import time

# ============================= CONFIG =============================
GDB = r"C:\path\to\Building_footprint.gdb"
IN_FEATURES = os.path.join(GDB, "Final_Buildings")               # output of Stage 1
OUT_REGULARIZED = os.path.join(GDB, "Final_Buildings_Regularized")  # -> input of Stage 3

MIN_AREA = 300          # drop footprints smaller than this after regularizing
BATCH_SIZE = 3000       # features processed per batch
# =================================================================

arcpy.env.overwriteOutput = True

total = int(arcpy.management.GetCount(IN_FEATURES)[0])
oid_field = arcpy.Describe(IN_FEATURES).OIDFieldName
print(f"Total {total} buildings, {BATCH_SIZE} per batch")

batch_num = 0
start_oid = 0

while start_oid < total:
    batch_num += 1
    end_oid = start_oid + BATCH_SIZE

    print(f"\n========== Batch {batch_num} (OID {start_oid} - {end_oid}) ==========")

    temp_layer = f"batch_layer_{batch_num}"
    arcpy.management.MakeFeatureLayer(
        IN_FEATURES,
        temp_layer,
        f"{oid_field} >= {start_oid} AND {oid_field} < {end_oid}",
    )

    selected = int(arcpy.management.GetCount(temp_layer)[0])
    if selected == 0:
        print("  -> Empty batch, skipping")
        start_oid = end_oid
        continue

    print(f"  -> Selected {selected}")

    temp_reg = os.path.join(GDB, f"reg_batch_{batch_num}")
    try:
        print("  -> Regularizing...")
        arcpy.ddd.RegularizeBuildingFootprint(
            in_features=temp_layer,
            out_feature_class=temp_reg,
            method="RIGHT_ANGLES",
            tolerance=5,
            precision=0.25,
            diagonal_penalty=1.5,
            min_radius=0.1,
        )

        with arcpy.da.UpdateCursor(temp_reg, ["SHAPE@AREA"]) as cursor:
            for row in cursor:
                if row[0] is None or row[0] < MIN_AREA:
                    cursor.deleteRow()

        reg_count = int(arcpy.management.GetCount(temp_reg)[0])
        print(f"  -> {reg_count} remaining after filtering")

        if reg_count > 0:
            if not arcpy.Exists(OUT_REGULARIZED):
                arcpy.management.CopyFeatures(temp_reg, OUT_REGULARIZED)
            else:
                arcpy.management.Append(temp_reg, OUT_REGULARIZED, "NO_TEST")
            print("  -> Appended")

    except Exception as e:
        print(f"  -> ERROR, skipping. Reason: {e}")

    finally:
        try:
            if arcpy.Exists(temp_reg):
                arcpy.management.Delete(temp_reg)
            arcpy.management.Delete(temp_layer)
        except Exception:
            pass
        arcpy.ClearWorkspaceCache_management()
        gc.collect()
        time.sleep(1)

    start_oid = end_oid

print("\nAll done.")
if arcpy.Exists(OUT_REGULARIZED):
    print(f"Final building count: {int(arcpy.management.GetCount(OUT_REGULARIZED)[0])}")
