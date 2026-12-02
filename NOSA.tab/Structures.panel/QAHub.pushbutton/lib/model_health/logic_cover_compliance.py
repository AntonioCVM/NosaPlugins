# -*- coding: utf-8 -*-
import os, sys

from Autodesk.Revit import DB

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from nosa_utils.rebar_read import host_cover_mm
from nosa_utils.revit_helpers import element_name, get_id_value
from nosa_utils.telemetry import log_swallowed
_LOG = u'ModelHealthHub/cover_compliance'

_EC2_LIMITS = {
    u'XC1 (dry/permanently wet)':   20.0,
    u'XC2 (wet, rarely dry)':       25.0,
    u'XC3 (moderate humidity)':     25.0,
    u'XC4 (cyclic wet/dry)':        30.0,
    u'XD1 (moderate chloride)':     35.0,
    u'XD2 (wet chloride)':          40.0,
    u'XS1 (airborne salt)':         35.0,
    u'XS2 (submerged)':             40.0,
    u'XS3 (tidal/splash)':          45.0,
}


def ec2_exposure_classes():
    return list(_EC2_LIMITS.keys())


def min_cover_for_class(exposure_class):
    return _EC2_LIMITS.get(exposure_class, 25.0)


def _host_name(host):
    try:
        return element_name(host) or u'Unknown'
    except Exception:
        log_swallowed(_LOG, u'_host_name')
    return u'Unknown'


def _host_category(host):
    try:
        if host.Category is not None:
            return host.Category.Name
    except Exception:
        log_swallowed(_LOG, u'_host_category')
    return u'Structural'


def collect_rebar(doc):
    # DB.Structure is not an attribute until its namespace is imported (IronPython)
    from Autodesk.Revit.DB.Structure import Rebar

    return list(
        DB.FilteredElementCollector(doc)
        .OfClass(Rebar)
        .ToElements()
    )


def analyse(doc, min_cover_mm):
    """One record per bar; its cover is the smallest cover set on the faces of its host."""
    results = []
    hosts = {}
    for rb in collect_rebar(doc):
        try:
            host_id = rb.GetHostId()
            key = get_id_value(host_id)
            if key not in hosts:
                host = doc.GetElement(host_id)
                cover = host_cover_mm(doc, host)
                hosts[key] = None if cover is None else (_host_name(host), _host_category(host), cover)
            if hosts[key] is None:
                continue
            name, category, cover = hosts[key]
            status = u'OK' if round(cover, 1) >= min_cover_mm else u'FAIL'
            results.append({
                'id':       get_id_value(rb.Id),
                'host':     name,
                'category': category,
                'cover_mm': round(cover, 1),
                'min_mm':   min_cover_mm,
                'status':   status,
                'element':  rb,
            })
        except Exception:
            log_swallowed(_LOG, u'analyse')
    return results

def summarise(results):
    total = len(results)
    fail  = sum(1 for r in results if r['status'] == u'FAIL')
    ok    = total - fail
    return total, ok, fail
