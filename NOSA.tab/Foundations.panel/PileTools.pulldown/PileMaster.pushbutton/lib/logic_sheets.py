# -*- coding: utf-8 -*-
"""
Logic for Sheet/Scope Box visibility.
"""
from Autodesk.Revit import DB
from pyrevit import revit
from nosa_utils.telemetry import log_swallowed
from nosa_utils import transactions as nosa_tx  # T8.1: no Revit failure dialogs
from nosa_utils.dynamic_params import ensure_dynamic_bound
_LOG = u'pilemaster'
class SheetLogic:
    def __init__(self, doc):
        self.doc = doc

    def get_scope_boxes(self):
        """Get all Scope Boxes."""
        return DB.FilteredElementCollector(self.doc)\
                 .OfCategory(DB.BuiltInCategory.OST_VolumeOfInterest)\
                 .WhereElementIsNotElementType()\
                 .ToElements()

    def map_zones_to_scope_boxes(self, zone_names, scope_boxes):
        """Map generic zone names to actual Scope Box elements."""
        mapping = {}
        for z in zone_names:
            # Simple fuzzy match
            for sb in scope_boxes:
                sb_name = getattr(sb, 'Name', None) or u''
                if z.lower() in sb_name.lower():
                    mapping[z] = sb
                    break
        return mapping

    def ensure_parameters(self, param_names, category_set):
        """Bind the Yes/No 'Show_in_' parameters to Structural Foundations; returns (count_added, error_or_None)."""
        # category_set is ignored: the binding is always OST_StructuralFoundation (kept for callers/tests)
        yes_no = DB.SpecTypeId.Boolean.YesNo
        result = ensure_dynamic_bound(
            self.doc, u'PileMaster', u'NOSA_Visibility',
            [(name, yes_no) for name in param_names],
            ['OST_StructuralFoundation'],
            group_type_name='Visibility',
            transaction_name=u'NOSA — Create Visibility Parameters')
        return len(result['bound']), u'; '.join(result['errors']) or None

    def update_visibility(self, elements, zone_mapping):
        """
        Check which zone each element is in and set 'Show_in_Zone' param.
        Auto-creates parameters if missing.
        """
        # 1. Prepare list of expected parameters
        param_names = ["Show_in_{}".format(z) for z in zone_mapping.keys()]
        
        # 2. Ensure parameters exist
        # result is (count, error_msg)
        p_result = self.ensure_parameters(param_names, None)
        
        # FIX: Ensure parameters allow "Vary by Group Instance"
        if elements:
             # Find ONE valid element for each parameter (efficiently)
             # Ideally one element has them all, but let's be safe.
             sample_el = elements[0]
             
             with nosa_tx.revit_transaction(u"NOSA — Enable Group Variance"):
                 for pname in param_names:
                     # Check if we need to enable it
                     p = sample_el.LookupParameter(pname)
                     if not p:
                         # Try finding one element that has it
                         for el in elements:
                             p = el.LookupParameter(pname)
                             if p: break
                             
                     if p:
                         try:
                             idef = p.Definition
                             if isinstance(idef, DB.InternalDefinition):
                                 if not idef.VariesAcrossGroups:
                                     idef.SetAllowVaryBetweenGroups(self.doc, True)
                         except Exception as e:
                             # print("Could not set vary by group for {}: {}".format(pname, e))
                             log_swallowed(_LOG, u'SheetLogic.update_visibility')
        
        updated_count = 0
        outside_count = 0
        
        # Track which elements are "covered" by at least one zone
        covered_ids = set()
        
        with nosa_tx.revit_transaction(u"NOSA — Update Sheet Visibility"):
            for z_name, sb in zone_mapping.items():
                param_name = "Show_in_{}".format(z_name)
                
                # Get bounding box of Scope Box
                bbox = sb.get_BoundingBox(None)
                if not bbox: continue
                
                # Check ALL elements for this zone
                for el in elements:
                    # 1. Get Parameter (Should exist now)
                    p = el.LookupParameter(param_name)
                    if not p: continue
                        
                    # 2. Check Containment (Intersection)
                    el_bbox = el.get_BoundingBox(None)
                    if not el_bbox: continue
                    
                    # Simple AABB Intersection
                    # Max1 >= Min2 and Max2 >= Min1 (for all axes)
                    b1 = el_bbox # Element
                    b2 = bbox    # Scope Box
                    
                    intersects = (
                        b1.Max.X >= b2.Min.X and b2.Max.X >= b1.Min.X and
                        b1.Max.Y >= b2.Min.Y and b2.Max.Y >= b1.Min.Y and
                        b1.Max.Z >= b2.Min.Z and b2.Max.Z >= b1.Min.Z
                    )
                    
                    if intersects:
                        covered_ids.add(el.Id)
                    
                    # 3. Set Value
                    val = 1 if intersects else 0
                    if p.AsInteger() != val:
                        p.Set(val)
                        updated_count += 1
            
            # Count outsiders
            for el in elements:
                if el.Id not in covered_ids:
                    outside_count += 1
                    
        return updated_count, outside_count, p_result
