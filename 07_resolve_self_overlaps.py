"""
Stage 7 - Resolve internal self-overlaps.

Finds every overlapping pair inside Buildings_Combined and decides which
polygon to drop from each pair:
  - if one has an nfirscd value and the other does not, drop the one without
  - otherwise drop the smaller polygon

The winners are written to Buildings_Combined_Final, followed by a final
overlap check and an nfirscd retention check.

Environment: ArcGIS Pro Python (arcpy).
"""

import arcpy

arcpy.env.overwriteOutput = True

target_fc = "Buildings_Combined"

# ============ Step 1: find all internal overlapping pairs ============
arcpy.analysis.Intersect(
    in_features=[target_fc, target_fc],
    out_feature_class="Combined_self_intx",
    join_attributes="ALL",
)

# Confirm the field names.
intx_fields = [f.name for f in arcpy.ListFields("Combined_self_intx")]
print("Intersect output fields:", intx_fields)

# Usually these two field names; adjust to match the printout above if needed.
fid1_field = "FID_Buildings_Combined"
fid2_field = "FID_Buildings_Combined_1"

# ============ Step 2: build an OID -> (nfirscd, area) lookup ============
oid_field = arcpy.Describe(target_fc).OIDFieldName
oid_info = {}
with arcpy.da.SearchCursor(target_fc, [oid_field, "nfirscd", "SHAPE@AREA"]) as cursor:
    for row in cursor:
        oid_info[row[0]] = {"nfirscd": row[1], "area": row[2]}


# ============ Step 3: decide which polygon to drop per pair ============
def decide_who_to_delete(oid1, oid2, info):
    """Return the OID that should be deleted."""
    a = info[oid1]
    b = info[oid2]
    a_has = a["nfirscd"] is not None and a["nfirscd"] != ""
    b_has = b["nfirscd"] is not None and b["nfirscd"] != ""

    # Rule 1: one has nfirscd and the other does not -> drop the one without.
    if a_has and not b_has:
        return oid2
    if b_has and not a_has:
        return oid1
    # Rules 2 & 3: both have or both lack nfirscd -> drop the smaller one.
    if a["area"] >= b["area"]:
        return oid2
    return oid1


oids_to_delete = set()
processed_pairs = set()

with arcpy.da.SearchCursor("Combined_self_intx", [fid1_field, fid2_field]) as cursor:
    for row in cursor:
        oid1, oid2 = row[0], row[1]
        if oid1 == oid2:
            continue  # skip a polygon intersecting itself
        # Sort the pair so (A, B) and (B, A) are treated as one.
        pair = tuple(sorted([oid1, oid2]))
        if pair in processed_pairs:
            continue
        processed_pairs.add(pair)
        # If one of them is already marked for deletion, no decision needed.
        if oid1 in oids_to_delete or oid2 in oids_to_delete:
            continue
        loser = decide_who_to_delete(oid1, oid2, oid_info)
        oids_to_delete.add(loser)

print(f"Preparing to delete {len(oids_to_delete)} overlapping polygons")

# ============ Step 4: back up, then delete ============
arcpy.management.CopyFeatures(target_fc, "Buildings_Combined_Final")

if oids_to_delete:
    # Process in batches to avoid overly long SQL statements.
    oid_list = list(oids_to_delete)
    batch_size = 500
    for i in range(0, len(oid_list), batch_size):
        batch = oid_list[i:i + batch_size]
        oid_str = ",".join(str(o) for o in batch)
        where_clause = f"{oid_field} IN ({oid_str})"
        arcpy.management.MakeFeatureLayer("Buildings_Combined_Final", "del_lyr", where_clause)
        arcpy.management.DeleteFeatures("del_lyr")
        arcpy.management.Delete("del_lyr")  # clean up the temp layer

# ============ Step 5: final verification ============
final_count = arcpy.management.GetCount("Buildings_Combined_Final")[0]
print(f"Buildings_Combined_Final total: {final_count}")

arcpy.analysis.CountOverlappingFeatures(
    in_features="Buildings_Combined_Final",
    out_feature_class="Final_Overlap_Check2",
    min_overlap_count=2,
)
final_overlap = arcpy.management.GetCount("Final_Overlap_Check2")[0]
print(f"Final overlap areas: {final_overlap}")

# Check nfirscd retention.
with arcpy.da.SearchCursor("Buildings_Combined_Final", ["nfirscd"]) as cursor:
    has_nfirscd = sum(1 for row in cursor if row[0] is not None and row[0] != "")
print(f"Polygons with an nfirscd value: {has_nfirscd}")
