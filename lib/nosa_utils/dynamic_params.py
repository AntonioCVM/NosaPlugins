# -*- coding: utf-8 -*-
"""Shared parameters whose names are only known at run time, with GUIDs reproducible across projects."""
import binascii
import hashlib
import io
import os

from nosa_utils.config_manager import ConfigManager
from nosa_utils.telemetry import log_swallowed
_LOG = u'nosa_utils.dynamic_params'

# Fixed forever: changing it gives every dynamic parameter a new GUID and breaks every existing project.
NOSA_PARAM_NAMESPACE = '0ab74495-6c5b-4de5-a7cf-0b1ca05dfbdf'

_DYNAMIC_FILE_NAME = '_shared_params_dynamic.txt'


def _uuid5_hex(namespace, name_bytes):
    """RFC 4122 version-5 UUID as 32 hex digits (hashlib only: same result as uuid.uuid5)."""
    ns_bytes = binascii.unhexlify(namespace.replace('-', ''))
    digest = hashlib.sha1(ns_bytes + name_bytes).hexdigest()[:32]
    value = int(digest, 16)
    value &= ~(0xc000 << 48)
    value |= 0x8000 << 48
    value &= ~(0xf000 << 64)
    value |= 5 << 76
    return '%032x' % value


def deterministic_guid(scope, group, name):
    """Lowercase 8-4-4-4-12 GUID for scope/group/name, identical on every machine and project."""
    key = u'{}/{}/{}'.format(scope, group, name).encode('utf-8')
    h = _uuid5_hex(NOSA_PARAM_NAMESPACE, key)
    return '-'.join([h[0:8], h[8:12], h[12:16], h[16:20], h[20:32]])


def nosa_params_file_path():
    """NOSA_Configs/_shared_params_dynamic.txt: NOSA's own shared-parameter file for dynamic names."""
    return os.path.join(ConfigManager.DEFAULT_CONFIG_DIR, _DYNAMIC_FILE_NAME)


def _bound_names(doc):
    names = set()
    iterator = doc.ParameterBindings.ForwardIterator()
    while iterator.MoveNext():
        key = iterator.Key
        if key is not None:
            names.add(key.Name)
    return names


def _ordered_definitions(definitions):
    pairs = list(definitions.items()) if hasattr(definitions, 'items') else list(definitions)
    seen = set()
    ordered = []
    for name, spec in pairs:
        if name not in seen:
            seen.add(name)
            ordered.append((name, spec))
    return ordered


def _ensure_file(path):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    if not os.path.isfile(path):
        # Revit opens an empty file as a new shared-parameter file
        io.open(path, 'w', encoding='utf-8').close()


def _definitions_for(def_file, group, scope, missing, report):
    """ExternalDefinitions for the missing names, created with deterministic GUIDs."""
    import System
    from Autodesk.Revit.DB import ExternalDefinitionCreationOptions
    grp = def_file.Groups.get_Item(group)
    if grp is None:
        grp = def_file.Groups.Create(group)
    found = []
    for name, spec in missing:
        guid = deterministic_guid(scope, group, name)
        try:
            defn = grp.Definitions.get_Item(name)
            if defn is not None:
                if str(defn.GUID).lower() != guid:
                    report['errors'].append(
                        u'{}: the NOSA shared-parameter file holds it with an unexpected GUID'.format(name))
                    continue
            else:
                options = ExternalDefinitionCreationOptions(name, spec)
                options.GUID = System.Guid(guid)
                defn = grp.Definitions.Create(options)
            found.append((name, defn))
        except Exception as e:
            report['errors'].append(u'{}: {}'.format(name, e))
    return found


def _bind(doc, found, category_names, group_type_name, transaction_name, report):
    from Autodesk.Revit.DB import (
        BuiltInCategory, CategorySet, GroupTypeId, InstanceBinding, Transaction, TransactionStatus)
    from nosa_utils import transactions as nosa_tx
    categories = CategorySet()
    for cat_name in category_names:
        try:
            category = doc.Settings.Categories.get_Item(getattr(BuiltInCategory, cat_name))
            if category is not None:
                categories.Insert(category)
        except Exception as e:
            report['errors'].append(u'Could not resolve category {}: {}'.format(cat_name, e))
    if categories.IsEmpty:
        report['errors'].append(u'No category to bind the parameters to.')
        return
    group_id = getattr(GroupTypeId, group_type_name, None) or GroupTypeId.Data
    bound = []
    with nosa_tx.guard(Transaction(doc, transaction_name)) as t:
        t.Start()
        for name, defn in found:
            try:
                if doc.ParameterBindings.Insert(defn, InstanceBinding(categories), group_id):
                    bound.append(name)
                else:
                    report['errors'].append(u'{}: Revit refused the binding'.format(name))
            except Exception as e:
                report['errors'].append(u'{}: {}'.format(name, e))
        status = t.Commit()
    if status == TransactionStatus.Committed:
        report['bound'].extend(bound)
    elif bound:
        report['errors'].append(u'Revit undid the binding of: {}'.format(u', '.join(bound)))


def ensure_dynamic_bound(doc, scope, group, definitions, category_names,
                         group_type_name='Data', transaction_name=u'NOSA — Bind Parameters'):
    """Bind run-time-named parameters from NOSA's own file; returns {'bound', 'already', 'errors'}."""
    report = {'bound': [], 'already': [], 'errors': []}
    existing = _bound_names(doc)
    missing = []
    for name, spec in _ordered_definitions(definitions):
        if name in existing:
            report['already'].append(name)
        else:
            missing.append((name, spec))
    if not missing:
        return report

    app = doc.Application
    original_path = app.SharedParametersFilename
    try:
        path = nosa_params_file_path()
        _ensure_file(path)
        app.SharedParametersFilename = path
        def_file = app.OpenSharedParameterFile()
        if def_file is None:
            report['errors'].append(u'Could not open the NOSA shared-parameter file: {}'.format(path))
            return report
        found = _definitions_for(def_file, group, scope, missing, report)
        if found:
            _bind(doc, found, category_names, group_type_name, transaction_name, report)
    except Exception as e:
        report['errors'].append(u'{}'.format(e))
    finally:
        try:
            app.SharedParametersFilename = original_path if original_path is not None else u''
        except Exception:
            log_swallowed(_LOG, u'ensure_dynamic_bound.restore')
    return report
