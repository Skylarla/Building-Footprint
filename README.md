# Building Footprint Extraction Pipeline
<img width="1385" height="928" alt="image" src="https://github.com/user-attachments/assets/b015aa6e-665c-4fb6-af37-4a1ace11cf21" />

A step-by-step pipeline that extracts building footprints from aerial imagery
using a deep learning model, cleans and regularizes them, compares the result
against an existing reference dataset, and produces a de-duplicated combined
layer.

The pipeline mixes two toolsets:

- **ArcGIS Pro / `arcpy`** for the imagery, geoprocessing, and GDB-editing steps
- **`geopandas` / `shapely` / `fiona`** for the geometry cleanup and change
  detection steps (these read and write the File Geodatabase via the
  `OpenFileGDB` driver)

## Pipeline stages

| # | Script | Environment | What it does |
|---|--------|-------------|--------------|
| 1 | `01_detect_buildings.py` | arcpy | Runs the `.dlpk` model over the raster tile by tile, filters tiny footprints, appends to one feature class. Supports resuming after an interruption. |
| 2 | `02_regularize.py` | arcpy | Regularizes footprints (right-angle method) in batches and drops small ones. |
| 3 | `03_clean_overlaps.py` | geopandas | Merges only overlapping polygon fragments; standalone polygons are left as-is. |
| 4 | `04_change_detection.py` | geopandas | Compares the cleaned layer against a reference ("beta") layer via IoU and writes the added / missing differences. |
| 5 | `05_filter_missing.py` | arcpy | Splits the "missing" differences into those already covered by Beta vs. those genuinely absent. |
| 6 | `06_combine.py` | arcpy | Uses Beta as the base, appends only the non-overlapping additions, and verifies the result (field retention, attribute counts, overlap count). |
| 7 | `07_resolve_self_overlaps.py` | arcpy | Resolves any remaining internal overlaps (keeps the record with an `nfirscd` value, otherwise the larger one) and re-checks. |

## Requirements

**arcpy stages (1, 2, 5, 6, 7)**

- ArcGIS Pro with the `arcpy` site package
- Image Analyst extension (Stage 1) and 3D Analyst extension (Stage 2)
- Deep learning framework installed for ArcGIS (Stage 1)
- Run these from the ArcGIS Pro Python environment (e.g. the *Python Command
  Prompt* or a Notebook inside the project)

**geopandas stages (3, 4)**

See `requirements.txt`. These can run in a standalone Python environment.

## Configuration

Each script has a clearly marked `CONFIG` block near the top. Before running,
update:

- **Paths** – the paths in these scripts use placeholders like
  `C:\path\to\Building_footprint.gdb`. Point them at your own geodatabase, model
  package, and scratch directory.
- **Layer names** – the input/output feature class names (e.g.
  `Final_Buildings`, `Building_Footprints_Beta`) must match your data.
- **Extent** (Stage 1) – set `XMIN/YMIN/XMAX/YMAX` to your processing area, in
  the same coordinate system as the raster.
- **Thresholds** – tile size, minimum areas, and the IoU threshold are all
  tunable in each CONFIG block.

> Layer handoff: every stage reads the layer the previous stage wrote. The
> building layer flows through the pipeline as:
>
> `Final_Buildings` (Stage 1) → `Final_Buildings_Regularized` (Stage 2)
> → `building_footprint_cleaned` (Stage 3), which Stage 4 then compares against
> the reference layer `Building_Footprints_Beta`.
>
> If you rename any of these to match your own data, update it in both the
> stage that writes it and the stage that reads it.

## Usage

Run the stages in order, checking the output layer of each before moving on:

```bash
# arcpy stages: run inside the ArcGIS Pro Python environment
python 01_detect_buildings.py
python 02_regularize.py

# geopandas stages: standalone environment
python 03_clean_overlaps.py
python 04_change_detection.py

# back to arcpy
python 05_filter_missing.py
python 06_combine.py
python 07_resolve_self_overlaps.py
```

Stages 6–7 assume the current ArcGIS workspace is set to the target
geodatabase (they reference feature classes by name). Run them inside an
ArcGIS Pro project pointed at that GDB, or set `arcpy.env.workspace` first.
