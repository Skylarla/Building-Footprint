"""
Stage 1 - Building detection via deep learning.

Runs a pretrained building-footprint model (.dlpk) over a large aerial raster
tile by tile. For each tile it detects buildings, drops footprints smaller than
a minimum area, and appends the results to a single output feature class.

Tiling keeps memory usage bounded on very large rasters, and `RESUME_FROM_ID`
lets you continue after an interruption instead of starting over.

Environment: ArcGIS Pro Python (arcpy).
"""

import arcpy
import os
import math
import gc
import time

# ============================= CONFIG =============================
# Source raster (mosaic dataset / image service layer name).
IN_RASTER = "DBO.Aerials2026_Eagle_View"

# Pretrained deep learning model package.
DLPK_PATH = r"C:\path\to\usa_building_footprints.dlpk"

# Project geodatabase (not used directly below, kept for reference).
WORKSPACE = r"C:\path\to\Building_footprint.gdb"

# Scratch location for intermediate tiles.
TEMP_DIR = r"C:\Temp\GIS_TempTiles"
SCRATCH_GDB = os.path.join(TEMP_DIR, "scratch.gdb")
OUT_FINAL = os.path.join(SCRATCH_GDB, "Final_Buildings")  # -> input of Stage 2

# Processing extent (projected coordinates matching the raster).
XMIN = 488978.901965297
YMIN = 1833921.28123404
XMAX = 622992.374072952
YMAX = 1936684.97509238

TILE_SIZE = 3000        # tile side length in map units
MIN_AREA_SQFT = 280     # drop detected footprints smaller than this
RESUME_FROM_ID = 8      # set to -1 to start from the beginning;
                        # otherwise the tile ID to resume from after a stop
# =================================================================

arcpy.env.overwriteOutput = True

if not os.path.exists(TEMP_DIR):
    os.makedirs(TEMP_DIR)
if not arcpy.Exists(SCRATCH_GDB):
    arcpy.management.CreateFileGDB(TEMP_DIR, "scratch")


def run():
    cols = math.ceil((XMAX - XMIN) / TILE_SIZE)
    rows = math.ceil((YMAX - YMIN) / TILE_SIZE)
    total = cols * rows
    print(f"Total {total} tiles ({cols} cols x {rows} rows)")

    # Get the actual footprint of the raster so we can skip empty tiles fast.
    desc = arcpy.Describe(IN_RASTER)
    img_xmin = desc.extent.XMin
    img_ymin = desc.extent.YMin
    img_xmax = desc.extent.XMax
    img_ymax = desc.extent.YMax
    print(f"Raster extent: X({img_xmin:.0f}-{img_xmax:.0f}) Y({img_ymin:.0f}-{img_ymax:.0f})")

    for tile_id in range(1, total + 1):

        if RESUME_FROM_ID > 0 and tile_id < RESUME_FROM_ID:
            continue

        r = (tile_id - 1) // cols
        c = (tile_id - 1) % cols
        curr_xmin = XMIN + c * TILE_SIZE
        curr_ymin = YMAX - (r + 1) * TILE_SIZE  # start from the top-left corner
        curr_xmax = curr_xmin + TILE_SIZE
        curr_ymax = curr_ymin + TILE_SIZE

        # Skip tiles that fall entirely outside the raster footprint.
        if (curr_xmax < img_xmin or curr_xmin > img_xmax or
                curr_ymax < img_ymin or curr_ymin > img_ymax):
            print(f"  [{tile_id}/{total}] Outside raster extent, skipping")
            continue

        temp_raw = os.path.join(SCRATCH_GDB, f"raw_{tile_id}")
        print(f"\n[{tile_id}/{total}] Processing...")

        try:
            # Step 1: run detection, using the environment extent to limit the
            # area instead of clipping the raster.
            with arcpy.EnvManager(
                gpuId=0,
                extent=f"{curr_xmin} {curr_ymin} {curr_xmax} {curr_ymax}",
            ):
                arcpy.ia.DetectObjectsUsingDeepLearning(
                    in_raster=IN_RASTER,
                    out_detected_objects=temp_raw,
                    in_model_definition=DLPK_PATH,
                    arguments=(
                        "padding 128;batch_size 4;threshold 0.5;"
                        "return_bboxes False;test_time_augmentation False;"
                        "merge_policy mean;tile_size 512"
                    ),
                    run_nms="NO_NMS",
                    confidence_score_field="Confidence",
                    class_value_field="Class",
                    max_overlap_ratio=0,
                    processing_mode="PROCESS_AS_MOSAICKED_IMAGE",
                    use_pixelspace="NO_PIXELSPACE",
                )

            count = int(arcpy.management.GetCount(temp_raw)[0])
            if count == 0:
                print("  -> No buildings detected, skipping")
                continue

            print(f"  -> Detected {count}")

            # Step 2: remove footprints smaller than the minimum area.
            with arcpy.da.UpdateCursor(temp_raw, ["SHAPE@AREA"]) as cursor:
                for row in cursor:
                    if row[0] < MIN_AREA_SQFT:
                        cursor.deleteRow()

            final_count = int(arcpy.management.GetCount(temp_raw)[0])
            print(f"  -> {final_count} remaining after filtering")

            # Step 3: append to the output feature class.
            if final_count > 0:
                if not arcpy.Exists(OUT_FINAL):
                    arcpy.management.CopyFeatures(temp_raw, OUT_FINAL)
                else:
                    arcpy.management.Append(temp_raw, OUT_FINAL, "NO_TEST")
                print("  -> Appended")

        except Exception as e:
            print(f"  -> ERROR, skipping. Reason: {e}")

        finally:
            try:
                if arcpy.Exists(temp_raw):
                    arcpy.management.Delete(temp_raw)
            except Exception:
                pass
            arcpy.ClearWorkspaceCache_management()
            time.sleep(1)
            gc.collect()

    print("\nDone.")
    if arcpy.Exists(OUT_FINAL):
        print(f"Total buildings: {int(arcpy.management.GetCount(OUT_FINAL)[0])}")


if __name__ == "__main__":
    run()
