# NOSA.extension — Fase 1 (inventario) y Fase 2 (compatibilidad)

Fecha: 2026-11-27. **No se ha modificado ningún archivo de la extensión.**

## 0. Alcance y método

| Aspecto | Detalle |
|---|---|
| Código analizado | Rama `develop` (checkout principal, el que carga Revit), commit `77754bf`. El worktree de esta sesión está 137 commits por detrás y no se ha usado como fuente. |
| Comprobado en vivo | Revit 2027.4 con rvt-mcp, sobre una copia desechable del modelo de pruebas (`Rebar test 2027 QR probe`, sin guardar). |
| Revit 2024–2026 | Solo por metadatos de las DLL de la API (qué miembros existen u obsoletos en cada año). No se ha ejecutado nada en esas versiones. |
| Revit 2023 | **No está instalado. Nada verificado.** |
| Pendiente | No hay prueba de humo botón a botón (Fase 5). "Riesgo bajo" significa "sin problemas detectados en el análisis", no "probado". |

Niveles de evidencia usados: **V** = ejecutado en vivo en 2027 · **H** = comprobado en vivo que el miembro no existe (la función no se ejecutó) · **M** = metadatos de la API · **C** = lectura de código.

## 1. Entorno verificado

| Componente | Valor |
|---|---|
| Revit activo | 2027.4, build 27.4.0.31 (instalados: 2024, 2025, 2026, 2027) |
| .NET | 10.0.15 en Revit 2027 |
| Motor pyRevit | IronPython 2.7.12 (netstandard2.0 sobre .NET 10). Disponibles además IPY 3.4.2 y CPython 3.12.3 |
| pyRevit | 7.1.0.26319, la última estable. Sus notas de versión declaran cualificación en Revit 2023–2027. El soporte de 2027 llegó en 6.4.0 |
| Motor de los 29 botones | IronPython 2.7 (ninguno tiene `#! python3`) |
| DLL externas | Ninguna dentro de la extensión |

## 2. Conclusiones

1. **Hay menos rotura por .NET 8/10 de lo esperado.** No hay DLL net48, `BinaryFormatter` ni `System.Web`.
2. **Lo que se rompe en 2026/2027** son cuatro puntos de API eliminada que fallan en silencio (sección 4.2, grupo A).
3. **El problema mayor no depende de la versión:** nombres de API que no existen en ningún año, dentro de `try/except`, dejan herramientas devolviendo 0 filas o "N/D" sin avisar (grupo B).
4. **El fallo de mayor impacto es de IronPython:** `json.dump` con "ñ" o "°" deja la configuración truncada (grupo C).
5. **El QR funciona en este PC en 2027.** No he reproducido tu error (sección 5).

## 3. Fase 1 — Inventario

### 3.1 Botones, interfaz y riesgo en 2027

Criterio: **Alto** = hay una función que no funciona en 2027 (aunque también falle antes). **Medio** = parte secundaria degradada o riesgo concreto sin verificar. **Bajo** = nada detectado.

Motor: IronPython 2.7 en todos. "WPF" = ventana WPF/XAML más avisos de `pyrevit.forms`.

| # | Botón | Ruta (`NOSA.tab/…`) | Propósito | Interfaz | Riesgo | Motivo |
|---|---|---|---|---|---|---|
| 1 | Data Tools | `Data/DataToolsHub` | Sincronización Excel, subproyectos, limpieza, vínculos, renombrado y auditoría de parámetros | WPF + diálogos WinForms | **Alto** | Excel sin `openpyxl` (C2); escritura JSON (C1) |
| 2 | Element Comments | `Data/ElementCommentsHub` | Comentarios automáticos por tipo de elemento | WPF | **Medio** | Guarda texto libre con `json.dump` (C1) |
| 3 | Parameter Hub | `Data/ParameterHub` | Inspección y edición de parámetros | WPF | **Medio** | Columna de grupo vacía (A5) |
| 4 | Project Setup | `Data/ProjectSetupWizard` | Información de proyecto, subproyectos y notas generales | WPF | **Bajo** | Nada detectado |
| 5 | Auto Dimensions | `Documentation/Annotations/AnnotationHub` | Acotado automático | WPF + WinForms (DoEvents) | **Bajo** | Nada detectado |
| 6 | Tags & Symbols | `Documentation/Annotations/AnnotationSuite` | Etiquetado y símbolos en lote | WPF | **Alto** | Cotas de elevación sin tipos (B11) |
| 7 | Text Tools | `Documentation/Annotations/TextTools` | Herramientas de texto (mayúsculas, etc.) | WPF | **Bajo** | Nada detectado |
| 8 | Issue Workflow Hub | `Documentation/IssueWorkflowHub` | Revisiones, emisiones y registro de planos | WPF | **Alto** | Añadir/quitar revisión no hace nada (B12); JSON (C1) |
| 9 | QR Code | `Documentation/QRCode` | Generar QR y colocarlo en cajetines | WPF | **Alto** | Fallo comunicado; depende de Python externo; borrado de imágenes (§5) |
| 10 | Sheet Export Hub | `Documentation/SheetExportHub` | Exportación PDF/DWG/DXF y edición de parámetros de plano | WPF + WinForms; System.Drawing | **Alto** | No guarda configuración con "ñ" o "°" (C1) |
| 11 | Sheet Hub | `Documentation/SheetHub` | Creación, colocación y numeración de planos | WPF | **Medio** | Importar/exportar Excel (C2) |
| 12 | View Hub | `Documentation/ViewHub` | Gestión de vistas, anulaciones y plantillas | WPF | **Medio** | Columna de plano siempre "—" (B10) |
| 13 | Footing Designer | `Foundations/FootingDesigner` | Diseño de zapatas | WPF | **Bajo** | Nada detectado |
| 14 | Add Piling | `Foundations/PileTools/AddPileToPilecap` | Añadir pilotes a encepados | WPF no modal + forms | **Medio** | La separación automática de pilotes no actúa en 2026/27 (A2); JSON (C1) |
| 15 | Create Pilecap | `Foundations/PileTools/CreatePilecapType` | Crear tipos de encepado | WPF | **Bajo** | Solo un respaldo muerto (B14) |
| 16 | Pilecap Geometry Check | `Foundations/PileTools/PilecapLoadChecker` | Comprobación de geometría y cargas de encepados | WPF | **Alto** | Parámetros editables vacíos (B9); cargas (C3) |
| 17 | Pile Master | `Foundations/PileTools/PileMaster` | Numeración, coordenadas, replanteo e informes de pilotes | WPF + WinForms | **Alto** | Excel (C2); variar por grupo (B13); estado de carga (C3) |
| 18 | Site Toolkit | `Foundations/SiteToolkit` | Consulta de topografía y puntos base | WPF | **Bajo** | Solo lectura |
| 19 | NOSA Dashboard | `NOSA/NOSA` | Panel de inicio de NOSA | WPF; System.Diagnostics | **Bajo** | Nada detectado |
| 20 | Rebar Automate | `Reinforcement/RebarAutomate` | Armado automático, planos y tablas de armadura | WPF no modal + WinForms | **Alto** | Ganchos (A3), submarcas (A4), recubrimientos (B3), Excel (C2) |
| 21 | Clash Viewer | `Structures/ClashViewer` | Lectura de informes de interferencias de Navisworks | WPF no modal | **Bajo** | No probado en esta sesión |
| 22 | Align Element to Column | `Structures/Elements/CenterBeamToColumn` | Alinear elementos con pilares | WPF | **Bajo** | Nada detectado |
| 23 | Element Join | `Structures/Elements/ElementJoin` | Unir geometría y orden de corte | WPF | **Bajo** | Nada detectado; JSON (C1) si hay texto no ASCII |
| 24 | Pour Sequence Planner | `Structures/Elements/PourSequencePlanner` | Planificación de fases de hormigonado | WPF | **Bajo** | Nada detectado |
| 25 | Structural Types | `Structures/Elements/StructuralTypeManager` | Gestión de tipos estructurales | WPF | **Bajo** | Nada detectado |
| 26 | Waffle Slab | `Structures/Elements/WaffleSlab` | Forjados reticulares | WPF | **Bajo** | Nada detectado; JSON (C1) si hay texto no ASCII |
| 27 | QA Hub | `Structures/QAHub` | Auditorías: estándares, armado, salud del modelo, robustez y planos | WPF + WinForms | **Alto** | A1, B4–B8; Excel (C2); analítico (C3) |
| 28 | Material Manager Pro | `Structures/Quantities/MaterialManager` | Gestión de materiales | WPF | **Bajo** | Nada detectado |
| 29 | Schedule Pro | `Structures/Quantities/StructuralSchedulePro` | Mediciones y tablas estructurales | WPF + WinForms | **Alto** | 0 filas (B1), 0 kg de armadura (B2), Excel (C2) |

Resumen: 10 de riesgo alto, 5 medio, 14 bajo.

### 3.2 Dependencias y API de Revit

Módulos base que usan casi todos (no se repiten en la tabla): `base_window`, `bootstrap`, `logging`, `telemetry`, `theme`, `usage`.

En "API más usadas", el número es el recuento aproximado de referencias.

| # | Botón | Módulos de `lib/nosa_utils` (además de la base) | XAML (en la carpeta del botón) | .NET / paquetes | API más usadas | Obsoletas, eliminadas o inexistentes |
|---|---|---|---|---|---|---|
| 1 | Data Tools | collectors, progress, revit_helpers, tabbed_hub, transactions, unit_conversion | shared_params/ui.xaml, ui.xaml, worksharing/ui.xaml | System.Windows.Forms, openpyxl (ausente) | FilteredElementCollector 17, Transaction 11, BuiltInCategory 8, BuiltInParameter 7, ElementId 7, ViewType 6, ModelPathUtils 2, ImportInstance 2 … | `ParameterType` eliminado, solo en respaldo protegido |
| 2 | Element Comments | dmu_lifecycle, revit_helpers, transactions | ui.xaml | — | BuiltInParameter 7, FilteredElementCollector 4, UpdaterRegistry 3, BuiltInCategory 2, ElementId 2, Element 2, ExtensibleStorage 1, IUpdater 1 … | `IntegerValue` en respaldo protegido |
| 3 | Parameter Hub | compat, diroots_tools_log, param_element_ops, revit_helpers, transactions, worksharing_quick | ui.xaml | — | FamilyInstance 2, BuiltInParameter 2, Transaction 2, BuiltInCategory 1, FilteredElementCollector 1, InternalDefinition 1 | **`Definition.ParameterGroup`** (eliminado 2025+) |
| 4 | Project Setup | general_notes, general_notes_sections, revit_helpers, shared_params, transactions, unit_conversion | general_notes_window.xaml, ui.xaml | — | FilteredElementCollector 2, Level 2, ViewSheet 2, Transaction 1, FilteredWorksetCollector 1, WorksetKind 1, Workset 1, BuiltInCategory 1 … | — |
| 5 | Auto Dimensions | collectors, revit_helpers, transactions, unit_conversion | ui.xaml | System.Windows.Forms | XYZ 10, Line 8, Solid 7, FilteredElementCollector 6, BuiltInCategory 6, Reference 4, ReferenceArray 4, LocationCurve 4 … | — |
| 6 | Tags & Symbols | label_layout, revit_helpers, tag_engine, tag_rules, unit_conversion | ui.xaml | — | BuiltInCategory 11, ViewType 9, FilteredElementCollector 8, DatumEnds 5, ElementId 4, XYZ 3, View 2, Reference 2 … | **`DB.SpotDimensionStyleType`** (no existe) |
| 7 | Text Tools | geometry, text_utils, transactions | ui.xaml | — | FilteredElementCollector 4, BuiltInParameter 4, Transaction 2, CategoryType 1, TextNote 1 | — |
| 8 | Issue Workflow Hub | export_io, general_notes, param_element_ops, rc_issue, rc_register, revit_helpers, shared_params, sheet_namer, sheet_protocol, transactions | ui.xaml | — | FilteredElementCollector 12, ViewSheet 10, Revision 6, BuiltInCategory 5, BuiltInParameter 5, ElementId 3, LocationPoint 1, LocationCurve 1 … | **`ViewSheet.AddRevision/RemoveRevision`** (no existen) |
| 9 | QR Code | revit_helpers, transactions, unit_conversion | ui.xaml | qrcode, Pillow (Python externo) | FilteredElementCollector 8, BuiltInCategory 3, Transaction 2, ImageInstance 2, BoxPlacement 2, XYZ 2, BuiltInParameter 2, IFamilyLoadOptions 1 … | — |
| 10 | Sheet Export Hub | general_notes, param_element_ops, protocol_rules, revit_helpers, shared_params, sheet_checks, sheet_protocol, transactions | column_chooser_dialog.xaml, confirm_export_dialog.xaml, edit_parameters_dialog.xaml, protocol_report_dialog.xaml, ui.xaml | System.Drawing, System.Windows.Forms | ViewType 10, ColorDepthType 7, ElementId 7, ACADVersion 5, ExportColorMode 4, PDFExportOptions 3, DWGExportOptions 3, PropOverrideMode 3 … | `IntegerValue` y `ExportLayerOptions` protegidos (las capas AIA no se aplican) |
| 11 | Sheet Hub | collectors, drawing_index, param_element_ops, revit_helpers, sheet_namer, sheet_protocol, tabbed_hub, transactions, unit_conversion | sheet_gen/ui.xaml, sheet_gen/ui_place.xaml, sheet_hub/ui.xaml | openpyxl (ausente) | ViewSheet 19, Transaction 14, FilteredElementCollector 11, Viewport 8, ViewType 6, BuiltInParameter 3, XYZ 3, ElementId 3 … | — |
| 12 | View Hub | collectors, revit_helpers, tabbed_hub, transactions, unit_conversion | view_manager/ui.xaml, view_overrides/ui.xaml, view_templates/ui.xaml, view_utilities/ui.xaml | — | ViewType 28, FilteredElementCollector 24, Transaction 17, XYZ 14, BuiltInParameter 8, ElementId 7, ViewDiscipline 6, ViewFamily 5 … | **`VIEW_ASSOCIATED_SHEET`** (no existe) |
| 13 | Footing Designer | revit_helpers, transactions, unit_conversion | ui.xaml | — | BuiltInParameter 6, FilteredElementCollector 6, BuiltInCategory 4, LocationPoint 2, ElementId 2, Transaction 2, WallFoundation 2, XYZ 1 … | — |
| 14 | Add Piling | config_manager, geometry, pilecap_utils, progress, revit_helpers, transactions, ui_helpers, unit_conversion | ui.xaml | — | XYZ 22, BuiltInParameter 7, FilteredElementCollector 3, BuiltInCategory 2, ElementTransformUtils 2, FamilyInstance 1, Options 1, FamilySymbol 1 … | `IntegerValue` en `pile_unjoin_dmu` (lib) |
| 15 | Create Pilecap | pilecap_utils, revit_helpers, transactions, unit_conversion | ui.xaml | — | FilteredElementCollector 6, XYZ 6, Line 5, CurveLoop 4, Transaction 3, BuiltInParameter 2, FloorType 2, Floor 2 … | `doc.Create.NewFloor` (inexistente 2024+) |
| 16 | Pilecap Geometry Check | geometry, revit_helpers, transactions, unit_conversion | ui.xaml | — | BuiltInParameter 5, LocationPoint 3, ElementId 2, FilteredElementCollector 2, BuiltInCategory 2, Structure.AnalyticalModelStick 1, LocationCurve 1 | **Modelo analítico antiguo** (eliminado); **`STRUCTURAL_BEAM_WIDTH_PARAM`** (no existe) |
| 17 | Pile Master | dmu_lifecycle, pilecap_utils, revit_helpers, tabbed_hub, transactions, unit_conversion | survey/ui.xaml, ui.xaml | System.Windows.Forms, openpyxl (ausente) | BuiltInParameter 47, BuiltInCategory 19, ElementId 13, FilteredElementCollector 12, LocationPoint 5, XYZ 5, SpecTypeId 4, ParameterType 4 … | `ParameterType`, `DisplayUnitType`, `PG_*` protegidos; **analítico antiguo**; **`GetAllowVaryBetweenGroups`** |
| 18 | Site Toolkit | revit_helpers | ui.xaml | — | BuiltInParameter 4, FilteredElementCollector 3, BasePoint 2, Architecture 1, Toposolid 1, PropertyLine 1 | Lee `TopographySurface` (formato antiguo; solo sus métodos de edición están obsoletos) |
| 19 | NOSA Dashboard | — | ui.xaml | System.Diagnostics | — | — |
| 20 | Rebar Automate | annotation_audit, callout_layout, compat, corbels, couplers, cover_rules, curved_beams, drawing_update, fabric, fit, haunch, joint_resolution, joints, label_layout, laps, links, loop_fit, mesh_rules, min_steel, nibs, pile_caps, polygon_section, presentation, protocol_rules, punching, rebar_catalog, rebar_qa, rebar_read, revit_capabilities, revit_compat, revit_helpers, rule_flags, shared_params, sloped, solids, standards, tabular, tag_engine, tag_rules, transactions, typical_details, unit_conversion, wall_rules, water_retaining, xlsx_writer | partitions.xaml, rebar_hub/ui.xaml, ui.xaml | System.Windows.Forms, openpyxl (ausente) | XYZ 422, Line 222, FilteredElementCollector 161, BuiltInCategory 107, BuiltInParameter 105, ElementId 48, Element 47, Curve 31 … | **`GetDefaultHookAngle`**, **`NumberVaryingLengthRebarsIndividually`** (eliminados 2027); **`REBAR_COVER_*`** (no existen); firmas antiguas de armado ya protegidas |
| 21 | Clash Viewer | export_io, revit_helpers, solids, transactions | ui.xaml | System.Diagnostics | XYZ 31, FilteredElementCollector 9, ElementId 5, Reference 5, DirectShape 3, OverrideGraphicSettings 3, BooleanOperationsUtils 2, BooleanOperationsType 2 … | — |
| 22 | Align Element to Column | geometry, revit_helpers, transactions, ui_helpers, unit_conversion | ui.xaml | — | BuiltInCategory 4, XYZ 3, Line 3, LocationCurve 2, ElementTransformUtils 2, FamilyInstance 1, Transaction 1 | — |
| 23 | Element Join | revit_helpers, solids, transactions, unit_conversion | ui.xaml | — | BuiltInCategory 7, JoinGeometryUtils 7, ElementId 2, FilteredElementCollector 1, SubTransaction 1, Transaction 1 | — |
| 24 | Pour Sequence Planner | revit_helpers, transactions | ui.xaml | — | FilteredElementCollector 5, BuiltInCategory 3, Transaction 2, ElementId 2, Level 1, FillPatternElement 1, OverrideGraphicSettings 1, Color 1 | — |
| 25 | Structural Types | diroots_tools_log, param_element_ops, revit_helpers, transactions, worksharing_quick | ui.xaml | — | BuiltInCategory 1, FamilySymbol 1, ElementType 1, FamilyInstance 1, FilteredElementCollector 1, Transaction 1 | — |
| 26 | Waffle Slab | geometry, transactions, unit_conversion | ui.xaml, ui_preview.xaml | — | Line 9, XYZ 9, BuiltInParameter 7, FilteredElementCollector 5, CurveLoop 5, ElementId 3, FloorType 2, BuiltInCategory 2 … | — |
| 27 | QA Hub | collectors, export_io, geometry, material_groups, mesh_rules, rebar_qa, revit_helpers, rule_flags, shared_params, solids, standards_audit, tabbed_hub, ties, transactions, unit_conversion | model_health/ui.xaml, rebar_qa/ui.xaml, robustness/ui.xaml, standards/ui.xaml, structural_qa/ui.xaml | System.Windows.Forms, openpyxl (ausente) | BuiltInCategory 115, BuiltInParameter 43, FilteredElementCollector 37, ElementId 31, ViewType 5, Transaction 4, LocationPoint 2, LocationCurve 2 … | **`IntegerValue`**; **`GetCategoryId`, `SheetUtils`, `TaggedLocalElementId`**; **varios BuiltInParameter inexistentes**; **analítico antiguo** |
| 28 | Material Manager Pro | revit_helpers, transactions | ui.xaml | — | FilteredElementCollector 6, BuiltInCategory 6, ElementId 5, BuiltInParameter 5, Transaction 4, Material 2 | — |
| 29 | Schedule Pro | revit_helpers, unit_conversion | ui.xaml | System.Windows.Forms, openpyxl (ausente) | BuiltInParameter 23, FilteredElementCollector 6, ElementId 3, FamilyInstance 2, Level 2, BuiltInCategory 2, Structure.StructuralMaterialType 1, Phase 1 … | **`FLOOR_LEVEL_OFFSET_PARAM`, `REBAR_*_LENGTH_PER_TYPE`** (no existen) |

Fuera de los botones: `Projects/Exports/` contiene 19 scripts puntuales (no se cargan en la cinta) y `lib/pilecap_utils/` no lo importa ningún botón.

## 4. Fase 2 — Diagnóstico

### 4.1 .NET Framework frente a .NET 8/10

| Punto revisado | Resultado |
|---|---|
| DLL solo net48, DLL propias | No hay |
| `System.Drawing` | Solo `lib/nosa_utils/theme.py` y SheetExportHub (`config.py`, `ui.py`). En 2027 construir colores funciona (**V**) |
| `System.Windows.Forms` | Solo diálogos y `DoEvents`. Funciona en 2027 (**V** diálogos) |
| `System.Web`, `BinaryFormatter` | No se usan |
| `AppDomain` | Solo `AppDomain.CurrentDomain.GetData/SetData` (`base_window.py:119`), válido en .NET 8+ (**C**) |
| `clr.AddReference` | Solo PresentationCore, PresentationFramework, System.Drawing y System.Windows.Forms |
| Conflictos de DLL | La extensión no aporta DLL. En 2027 hay varias copias de Newtonsoft.Json 13 de otros complementos; la extensión no depende de ellas |
| `imp` | Solo en `lib/nosa_utils/bootstrap.py` |

### 4.2 Revit API y errores detectados

#### Grupo A — Rotos en 2026/2027 (o 2025+)

| # | Dónde | Problema | Efecto | Ev. |
|---|---|---|---|---|
| A1 | `lib/nosa_utils/standards_audit.py:80–185` | `ElementId.IntegerValue`, eliminado en 2026 | Auditoría de estándares de QA Hub rota | V |
| A2 | `lib/nosa_utils/pile_unjoin_dmu.py:15` (lo registra `startup.py`) | Igual; la excepción se traga | La separación automática de pilotes deja de actuar | V |
| A3 | `RebarAutomate/lib/shape_images.py:147, 238` | `RebarShape.GetDefaultHookAngle` no existe en 2027 | Ángulos de gancho perdidos en 15 formas del modelo de prueba. Usar `GetTerminationsData()` | V |
| A4 | `RebarAutomate/lib/rebar_batch.py:214–233` | `NumberVaryingLengthRebarsIndividually` no existe en 2027 | Submarcas de conjuntos variables sin aplicar. Usar `NumberingMethod` | V |
| A5 | `ParameterHub/lib/logic_param_inspector.py:91` | `Definition.ParameterGroup` no existe en 2025+ | Columna de grupo vacía. Usar `GetGroupTypeId()` | V |

Ya resueltos en tu código (no tocar): `ElementId` mediante `revit_helpers`, creación de armado con las firmas nuevas, ganchos y orientación en `rebar_engine`, respaldos de `ParameterType`/`DisplayUnitType` en PileMaster.

#### Grupo B — Rotos en todas las versiones 2024–2027 (nombres que no existen)

| # | Herramienta y archivo | Nombre inexistente | Efecto medido | Ev. |
|---|---|---|---|---|
| B1 | Schedule Pro, `logic_schedule_pro.py:52–66` | `FLOOR_LEVEL_OFFSET_PARAM` | 20 elementos, **0 filas** | V |
| B2 | Schedule Pro, `logic_structural_bom.py:225–265` | `REBAR_TOTAL_LENGTH_PER_TYPE`, `REBAR_ELEM_LENGTH_PER_TYPE` | 12 filas, **0 kg de armadura** | V |
| B3 | Rebar Hub, `logic_rebar_auditor.py:134–165` | `REBAR_COVER_*`, `DB.RebarCoverType` | **147 barras, todas "N/D"** | V |
| B4 | QA Hub, `logic_cover_compliance.py:39–46` | `COVER_TYPE_BOTTOM_COVER` y otros dos | **147 barras, 0 filas**: el control de recubrimientos no informa nada | V |
| B5 | QA Hub, `logic_schedule_impact.py:48, 66, 81` | `GetCategoryId`, `DB.SheetUtils` | 8 tablas de armadura existentes, devuelve 0 | V (`SheetUtils`: H) |
| B6 | QA Hub, `logic_connection_checker.py:52, 68–69` | `INSTANCE_STRUCT_USAGE_TEXT_PARAM`, `COLUMN_*_ATTACHMENT_PARAM` | 4 vigas y 5 pilares, 0 incidencias | V |
| B7 | QA Hub, `logic_analytical_health.py:109` | `STRUCTURAL_ANALYTICAL_MODEL_ENABLED` | 0 filas, 20 excepciones tragadas | V |
| B8 | QA Hub, `logic_drawing_checker.py:104–150` | `IndependentTag.TaggedLocalElementId` | Todo aparece como "sin etiqueta" | H |
| B9 | Pilecap Geometry Check, `logic.py:432–485` | `STRUCTURAL_BEAM_WIDTH_PARAM` | Parámetros editables **siempre vacíos** | V |
| B10 | View Hub, `logic_template_guard.py:270–281` | `VIEW_ASSOCIATED_SHEET` | 55 vistas colocadas, plano siempre "—" | V |
| B11 | Tags & Symbols, `logic_annotation_batch.py:76–78` | `DB.SpotDimensionStyleType` | Lista de tipos de cota de elevación vacía | V |
| B12 | Issue Workflow Hub, `logic_revision_tracker.py:88–115` | `ViewSheet.AddRevision`/`RemoveRevision` | "Revision added to 0 sheet(s)". Usar `Set/GetAdditionalRevisionIds` | H |
| B13 | Pile Master, `logic_sheets.py:159–197` | `GetAllowVaryBetweenGroups` | Nunca activa "variar entre grupos"; además parece ejecutarse fuera de la transacción | H |
| B14 | Create Pilecap, `logic.py:153, 174` | `doc.Create.NewFloor` | Respaldo muerto que ocultaría el error real de `Floor.Create` | M |

#### Grupo C — Dependencias y entorno (todas las versiones)

| # | Dónde | Problema | Ev. |
|---|---|---|---|
| C1 | `base_window.SaveConfig`, `export_io`, `theme`, `usage` y el resto de unos 25 puntos de escritura | `json.dump` lanza `UnicodeDecodeError` con "ñ" o "°" y deja **JSON truncado**. `_export_io.json` está corrupto ahora mismo; Sheet Export Hub registra 89 fallos al guardar su configuración (2025–2027). La ruta de tu perfil contiene "ñ" | V |
| C2 | Data Tools, Sheet Hub, Pile Master, Rebar Automate, QA Hub, Schedule Pro | `openpyxl` **no existe** en este pyRevit: las funciones `.xlsx` no funcionan. `xlsxwriter` sí está y ya tienes `nosa_utils/xlsx_writer.py` para escribir; para leer hay que reutilizar un lector propio | V (ausencia) / C |
| C3 | Pilecap Geometry Check, Pile Master, QA Hub | API analítica antigua eliminada: cargas y estado analítico siempre vacíos o "Unknown". Requiere portar a los elementos analíticos actuales | M / C |
| C4 | `lib/nosa_utils/shared_params.py:299–305` | Se prueba `System.Guid(nombre)` y se registra la excepción cada vez (262 entradas). No rompe nada; es ruido y coste en bucles | C |

### 4.3 IronPython frente a CPython

- Los 368 archivos Python se analizan sin errores de sintaxis con Python 3.12. Eso no garantiza que funcionen en CPython: quedan diferencias de ejecución (interfaces .NET, `unicode`, WPF).
- Recomendación: **mantener IronPython 2.7** como motor único. Funciona en 2027 y pyRevit lo cualifica de 2023 a 2027. Migrar a CPython es un proyecto aparte y no es necesario para tus objetivos.
- El punto débil real de IronPython es C1 (unicode en JSON).

### 4.4 pyRevit

- Usa 7.1.0 en todas las versiones. La extensión no emplea ninguna de las API eliminadas en 7.0/7.1.
- pyRevit 6.5.0 declaró obsoleta la lectura de metadatos en el propio script (`__title__`, `__doc__`…). Tus 29 botones los usan: conviene pasarlos a `bundle.yaml`.
- Riesgo conocido ajeno a tu código: incidencia de pyRevit #3806 (posible cierre con WebView2 en 2021–2024).

### 4.5 Revit 2023 (sin verificar)

- 2023 no tiene `ElementId.Value` ni el constructor con `Int64` (llegaron en 2024). Hay llamadas directas a `DB.ElementId(Int64(...))` en Pile Master, Rebar Hub, QA Hub y Schedule Pro que conviene pasar por `element_id_from_int`.
- `BindingMap.Insert` con `ForgeTypeId` (`shared_params.py:275`, Pile Master) puede no existir.
- `Toposolid` no existe en 2023; Site Toolkit parece protegerlo con `try`.
- Para declarar soporte de 2023 hace falta instalarlo o probarlo en otro equipo.

## 5. Caso concreto: generador de QR

### 5.1 Qué se ha probado

| Paso | Resultado en 2027 |
|---|---|
| Localizar Python externo | Encuentra tu Python 3.12 del sistema, con `qrcode` y Pillow (**V**) |
| Generar PNG | Correcto, 164 776 bytes; la ventana muestra "Ready" y la vista previa (**V**) |
| Colocar en cajetines | **No verificado.** rvt-mcp bloqueó la edición de familias (`REVIT_OPERATION_REQUIRES_USER`) y no se reintentó |
| Registro de errores | No hay ninguna entrada de QR en `nosa_errors.log` |

No hay traza que entregar: en este equipo no falla hasta donde he podido llegar.

### 5.2 Causa raíz más probable de la generación

El generador depende de un programa que no forma parte de la extensión:

1. `qr_generator._get_engines_dir()` busca `CPY*` en `bin\netcore\engines`; el CPython de pyRevit está en `bin\cengines`. **Nunca se usa** (**V/C**).
2. Aunque lo encontrase, ese CPython no tiene `qrcode`, Pillow ni `pip` (**V**).
3. Por tanto necesita un Python instalado en Windows. Sin él: "Python 3 not found". Sin los paquetes: instala con `pip` en tiempo de ejecución, y si falla (sin red, políticas, sin permisos) solo se ve "QR subprocess exited with code N", sin el error real (**C**).

Esto explica un fallo en un equipo concreto, pero **no es específico de 2027**. Si en tu caso la imagen se genera y falla al colocarla en el cajetín, la causa es otra y necesito la traza.

### 5.3 Defectos adicionales en la colocación (lectura de código)

- `tb_logic._find_qr_images` borra **todas** las imágenes de proporción 0,4–2,5 de la familia: puede eliminar logotipos.
- `_reload_via_file` guarda la familia como `nosa_tb_*.rfa`; al cargarla entraría como una familia distinta.
- Los errores no se escriben en el log.
- Hay un mensaje en español en `qr_generator.py` (ruta de matriz, aparentemente sin uso) y 8 archivos `_demo_*.png` (~1,8 MB).

### 5.4 Soluciones

| Opción | Ventajas | Inconvenientes |
|---|---|---|
| **A. Codificador QR en Python puro dentro de `lib/` + dibujo con WPF** (recomendada) | Sin Python externo, sin `pip`, sin subproceso, sin `System.Drawing`. Mismo código en 2023–2027. Mantiene el diseño actual (puntos, localizadores naranja, logotipo) y sirve igual con CPython | Hay que incorporar y probar el codificador (adaptar uno con licencia MIT, citándolo) |
| B. Vectorial con regiones rellenas en el cajetín | Nítido a cualquier escala, sin imagen | Sigue exigiendo editar y recargar la familia; el logotipo seguiría siendo imagen |
| C. DLL QRCoder `netstandard2.0` | Codificador muy probado | Binario que distribuir, posible conflicto de versiones con otros complementos |

**Recomiendo A**, y de paso: sustituir solo la imagen del QR (identificada por nombre/tamaño), conservar el nombre de la familia al recargar y registrar los errores. No hace falta detección de versión. La validación sería decodificar el PNG generado con un lector independiente y probar la colocación en 2027 y 2024.

### 5.5 Lo que necesito de ti

El texto exacto de tu error (o una captura) y en qué paso aparece. O bien: en la instancia de pruebas de 2027, pulsa QR → generar → colocar en cajetines y recojo el resultado. En la familia "NOSA Titleblock A1 QR" de esa copia puede haber quedado abierto un documento de familia de mi intento.

## 6. Lista priorizada

Esfuerzo: S (horas) · M (1–2 días) · L (más).

| Orden | Cambio | Resuelve | Esfuerzo |
|---|---|---|---|
| 1 | **QR**: opción A y corrección de la colocación en cajetines | §5 | M |
| 2 | Escritor JSON único y atómico en `lib/`, usado por todos; reparar `_export_io.json` | C1 | S |
| 3 | Roturas 2025–2027 | A1–A5 | S |
| 4 | Resultados vacíos en herramientas de uso diario: recubrimientos, tablas, mediciones | B1–B5 | M |
| 5 | Resto de nombres inexistentes, y una regla de lint que los detecte al hacer commit | B6–B14 | M |
| 6 | Excel sin `openpyxl` (escritura y lectura) | C2 | M |
| 7 | Cargas y estado con la API analítica actual | C3 | L |
| 8 | Soporte 2023 (requiere un Revit 2023 para probar) | §4.5 | S + pruebas |
| 9 | Después: Fase 3 (rendimiento, con tiempos), Fase 4 (interfaz) y Fase 5 (calidad y pruebas de humo) | | L |

En cada plugin: explicación breve, código completo, prueba en 2027 y en 2024, y tiempos antes/después. No se elimina funcionalidad sin preguntarte.

## 7. Decisiones antes de empezar

| Tema | Conflicto | Mi recomendación |
|---|---|---|
| Idioma de la interfaz | Pides textos en español; `CLAUDE.md` exige **inglés británico** en toda la interfaz | Centralizar los textos en un archivo de recursos, con inglés británico por defecto y español como segundo idioma |
| Iconos | Pides 32×32; `CLAUDE.md` fija 96×96 (ya tienes `icon.dark.png` en los 29 botones) | Mantener 96×96, que pyRevit reduce con nitidez |
| Versiones | Pides 2023–2027; `CLAUDE.md` dice 2024–2027 y 2023 no está instalado | Escribir código compatible con 2023 y declararlo "no verificado" hasta probarlo |
| Metadatos | Pides `__title__`, `__min_revit_ver__`… en el script; pyRevit los marca obsoletos | Usar `bundle.yaml` |
| Rama de trabajo | Este worktree está atrasado | Partir de `develop` en una rama nueva |

## 8. Incidencias de este análisis

- Mi prueba de la ventana QR, al cerrarla, escribió `win_w: 0.0` y `win_h: 0.0` en tu `NOSA_Configs\_qr_code.json`. No conozco los valores anteriores. El efecto es que la ventana abre con el tamaño por defecto; la última URL y el modo oscuro no cambiaron.
- Abrir el modelo de pruebas disparó una transacción automática de Revit ("Precast Update Configuration") en memoria. No se ha guardado.
- En el checkout principal hay cambios sin confirmar que no son de esta sesión (`NOSA_GeneralNotes.txt` y una copia de seguridad).
- No se han ejecutado los 102 archivos `test_*.py` de `develop`.
