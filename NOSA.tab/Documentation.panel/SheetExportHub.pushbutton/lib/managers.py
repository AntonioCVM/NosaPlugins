# -*- coding: utf-8 -*-
import os
import datetime
from Autodesk.Revit import DB
from config import Config
from utils import Utils
from nosa_utils.json_io import read_json, write_json
from nosa_utils.logging import Logger
from nosa_utils.telemetry import log_swallowed
from nosa_utils.revit_helpers import element_id_from_int
_LOG = u'SheetExportHub/managers'

logger = Logger()

class ViewSetManager:
    """Gestor de conjuntos de vistas/sheets guardados"""

    @staticmethod
    def get_all_sets():
        sets = []
        try:
            if os.path.exists(Config.VIEWSETS_DIR):
                for filename in os.listdir(Config.VIEWSETS_DIR):
                    if filename.endswith('.json'):
                        sets.append(filename.replace('.json', ''))
        except Exception:
            log_swallowed(_LOG, u'get_all_sets')
        return sorted(sets)

    @staticmethod
    def save_set(name, sheet_ids):
        try:
            filepath = os.path.join(Config.VIEWSETS_DIR, "{}.json".format(name))
            data = {
                'name': name,
                'sheet_ids': [str(Utils._get_element_id_value(sid)) for sid in sheet_ids],
                'created': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            write_json(filepath, data)
            return True
        except Exception:
            return False

    @staticmethod
    def load_set(name):
        try:
            filepath = os.path.join(Config.VIEWSETS_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                data = read_json(filepath)
                return [element_id_from_int(sid) for sid in data.get('sheet_ids', [])]
        except Exception:
            log_swallowed(_LOG, u'load_set')
        return []

    @staticmethod
    def delete_set(name):
        try:
            filepath = os.path.join(Config.VIEWSETS_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                os.remove(filepath)
                return True
        except Exception:
            log_swallowed(_LOG, u'delete_set')
        return False

    @staticmethod
    def rename_set(old_name, new_name):
        try:
            old_path = os.path.join(Config.VIEWSETS_DIR, "{}.json".format(old_name))
            new_path = os.path.join(Config.VIEWSETS_DIR, "{}.json".format(new_name))

            if os.path.exists(old_path):
                data = read_json(old_path)

                data['name'] = new_name

                write_json(new_path, data)

                os.remove(old_path)
                return True
        except Exception:
            log_swallowed(_LOG, u'rename_set')
        return False


class NamingProfileManager:
    """Gestor de perfiles de nomenclatura"""

    @staticmethod
    def get_all_profiles():
        profiles = []
        try:
            if os.path.exists(Config.NAMING_PROFILES_DIR):
                for filename in os.listdir(Config.NAMING_PROFILES_DIR):
                    if filename.endswith('.json'):
                        profiles.append(filename.replace('.json', ''))
        except Exception:
            log_swallowed(_LOG, u'get_all_profiles')
        return sorted(profiles)

    @staticmethod
    def save_profile(name, naming_builder):
        try:
            filepath = os.path.join(Config.NAMING_PROFILES_DIR, "{}.json".format(name))
            data = {
                'name': name,
                'naming': naming_builder.to_dict(),
                'created': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            write_json(filepath, data)
            return True
        except Exception:
            return False

    @staticmethod
    def load_profile(name):
        try:
            filepath = os.path.join(Config.NAMING_PROFILES_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                return read_json(filepath).get('naming', None)
        except Exception:
            log_swallowed(_LOG, u'load_profile')
        return None

    @staticmethod
    def delete_profile(name):
        try:
            filepath = os.path.join(Config.NAMING_PROFILES_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                os.remove(filepath)
                return True
        except Exception:
            log_swallowed(_LOG, u'delete_profile')
        return False

    @staticmethod
    def rename_profile(old_name, new_name):
        try:
            old_path = os.path.join(Config.NAMING_PROFILES_DIR, "{}.json".format(old_name))
            new_path = os.path.join(Config.NAMING_PROFILES_DIR, "{}.json".format(new_name))

            if os.path.exists(old_path):
                data = read_json(old_path)

                data['name'] = new_name

                write_json(new_path, data)

                os.remove(old_path)
                return True
        except Exception:
            log_swallowed(_LOG, u'rename_profile')
        return False


class ExportPresetManager:
    """
    Gestor de presets de exportación completos: nomenclatura + formatos +
    carpeta destino + modo de color, todo en un único conjunto con nombre.
    Sustituye al antiguo ExportProfileManager (apuntaba a controles WinForms
    que ya no existen en la UI WPF actual).
    """

    @staticmethod
    def get_all_presets():
        presets = []
        try:
            if os.path.exists(Config.EXPORT_PRESETS_DIR):
                for filename in os.listdir(Config.EXPORT_PRESETS_DIR):
                    if filename.endswith('.json'):
                        presets.append(filename.replace('.json', ''))
        except Exception:
            log_swallowed(_LOG, u'get_all_presets')
        return sorted(presets)

    @staticmethod
    def save_preset(name, naming_builder, output_folder, subfolder, export_formats, force_black,
                     dwg_setup_name=None, combined_pdf_name=None):
        try:
            filepath = os.path.join(Config.EXPORT_PRESETS_DIR, "{}.json".format(name))
            data = {
                'name': name,
                'version': Config.VERSION,
                'created': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'naming': naming_builder.to_dict(),
                'output_folder': output_folder,
                'subfolder': subfolder,
                'export_formats': export_formats,
                'force_black': force_black,
                'dwg_setup_name': dwg_setup_name,
                'combined_pdf_name': combined_pdf_name,
            }
            write_json(filepath, data)
            return True
        except Exception as e:
            logger.error("Error saving export preset", e)
            return False

    @staticmethod
    def load_preset(name):
        try:
            filepath = os.path.join(Config.EXPORT_PRESETS_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                return read_json(filepath)
        except Exception as e:
            logger.error("Error loading export preset", e)
        return None

    @staticmethod
    def delete_preset(name):
        try:
            filepath = os.path.join(Config.EXPORT_PRESETS_DIR, "{}.json".format(name))
            if os.path.exists(filepath):
                os.remove(filepath)
                return True
        except Exception:
            log_swallowed(_LOG, u'delete_preset')
        return False


class LanguageManager:
    """Gestor de configuración de idioma"""

    @staticmethod
    def load_language():
        try:
            if os.path.exists(Config.LANGUAGE_FILE):
                return read_json(Config.LANGUAGE_FILE).get('language', 'en-GB')
        except Exception:
            log_swallowed(_LOG, u'load_language')
        return 'en-GB'

    @staticmethod
    def save_language(language_code):
        try:
            write_json(Config.LANGUAGE_FILE, {'language': language_code})
            return True
        except Exception:
            return False


class RecentExportsManager:
    """Gestor de historial de exportaciones"""

    @staticmethod
    def save_recent_export(results):
        """Guarda exportación con manejo mejorado de errores"""
        try:
            history = []
            if os.path.exists(Config.RECENT_EXPORTS_FILE):
                try:
                    history = read_json(Config.RECENT_EXPORTS_FILE)
                except Exception:
                    history = []

            export_data = {
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'success': results.get('success', 0),
                'failed': results.get('failed', 0),
                'total': results.get('total', 0),
                'elapsed_time': round(results.get('elapsed_time', 0), 2),
                'version': Config.VERSION
            }

            history.insert(0, export_data)
            history = history[:20]

            write_json(Config.RECENT_EXPORTS_FILE, history)

        except Exception as e:
            logger.warning("Error saving export history", e)

    @staticmethod
    def get_recent_exports():
        try:
            if os.path.exists(Config.RECENT_EXPORTS_FILE):
                return read_json(Config.RECENT_EXPORTS_FILE)
        except Exception:
            log_swallowed(_LOG, u'get_recent_exports')
        return []
