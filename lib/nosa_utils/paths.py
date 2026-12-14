# -*- coding: utf-8 -*-
"""Where NOSA keeps its per-user config files."""
import os


def configs_dir():
    return os.path.join(os.getenv('APPDATA', ''), 'pyRevit', 'Extensions', 'NOSA.extension', 'NOSA_Configs')
