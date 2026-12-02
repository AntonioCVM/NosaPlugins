# CHANGELOG parcial — rama `fix/compat-2027` (puntos 1 a 6)

Versiones objetivo: Revit 2024, 2025, 2026 y 2027. Motor: IronPython 2.7. Nada está subido (push).

## Commits

| Commit | Punto | Contenido |
|---|---|---|
| 86d6c58 | — | Informe de fases 1 y 2 (`docs/FASE1_2_COMPATIBILIDAD.md`) |
| 61062f0 | incidencia | `base_window` ignora tamaños de ventana de 0 o menores de 300 px al restaurar |
| 1c0aa9e | 1. QR | Codificador QR en Python puro (`lib/nosa_utils/qr_encoder.py`), dibujo WPF sin `System.Drawing`, sustitución solo de la imagen marcada del cajetín, errores en `nosa_errors.log`, sin ruta de matriz muerta ni `_demo_*.png` |
| e244b7b | 2. JSON (C1) | Un único escritor JSON atómico UTF-8 para todos los ajustes |
| 9113ecf | 3. A1–A5 | Miembros eliminados en Revit 2025–2027 sustituidos por equivalentes |
| ecf3ab1 | 4. B1–B5 | Informes que leían nombres que no existen en la API |
| 635a5e0 | 5. B6–B14 | Nueve herramientas más con nombres de API inexistentes |
| 7939754 | 5. (cierre) | Comprobación automática de nombres de API 2024–2027, capas AIA en DWG, QR sin URL por defecto, Element Join con todo preseleccionado, `lib/pilecap_utils` eliminado |
| 91ddf8e | 6. Excel (C2) | `.xlsx` sin openpyxl: lector propio y escritor con estilos |
| 43bfc09 | 8. GUID (C4) | `is_guid()` antes de `System.Guid`; `ElementId` por `element_id_from_int` |
| 9cf4ef6 | — | Nota obsoleta de `pilecap_utils` fuera del README |

## Excel (C2)

- `lib/nosa_utils/xlsx_reader.py`: zip + XML (cadenas compartidas y en línea, números, booleanos, fechas,
  celdas dispersas, hoja por nombre o índice, `XlsxError` explícito).
- `lib/nosa_utils/xlsx_writer.py`: `write_styled_xlsx` (fuentes, relleno, bordes, alineación, celdas combinadas,
  paneles fijos, anchos). `write_xlsx` no cambia.
- Portados: DataToolsHub, SheetHub, PileMaster (3 exportaciones), RebarAutomate (BS 8666 y planilla),
  StructuralSchedulePro y QAHub. Un test impide volver a importar openpyxl.

## Pruebas

894 superadas: 556 (`tests`) + 278 (RebarAutomate) + 47 (ClashViewer) + 13 (ElementJoin). El comprobador de nombres
de API da 0 problemas y 0 entradas obsoletas; `pending.txt` queda vacío.

## Sin verificar en vivo

- B1–B14, A1–A5 y C1 (solo pruebas automáticas y el comprobador de nombres).
- `DWGExportOptions.LayerMapping = "AIA"`: Revit debe aceptar el nombre del estándar; revisar los nombres de capa del DWG.
- Excel real: los `.xlsx` generados se releen con el lector propio, pero no se han abierto en Excel.
- QR: el codificador se decodificó con un lector independiente (84 símbolos, 0 discrepancias); el PNG dibujado por
  WPF no se decodificó y la colocación en el cajetín se probó en 2024.3, no en 2027.
- Compilación con IronPython 2.7 de los archivos nuevos: solo `py_compile` en CPython.

## Pendiente / decisiones

- `C:\Program Files\Autodesk\Revit\Addins\2027\Bibim.Core.addin` no se pudo borrar (requiere administrador).
- Arreglados después: `rename_set`/`rename_profile` ya no borran el archivo; `batch_grid_bubbles` actúa en ambos extremos; los dos snapshots inválidos se eliminaron.
- Botón «Import loads (Excel)» en PilecapLoadChecker y en la pestaña de cargas de QAHub: valida el Excel y lo copia a `NOSA_Configs\foundation_loads.xlsx`.
- QR: casilla opcional que quita el parámetro `e=` del enlace de SharePoint (más grande el punto, menos módulos); no hay acortador sin servidor.

## API analítica (C3, opción A)

- `lib/nosa_utils/analytical.py`: asociación físico→analítico (`AnalyticalToPhysicalAssociationManager`), apoyos (`BoundaryConditions`), liberaciones por extremo, fuerzas de miembro (`GetMemberForces`, kN y kN·m con `UnitUtils`) y hoja de cargas manuales.
- Migrados QAHub (salud analítica y cargas de cimentación), PileMaster (estado de carga) y PilecapLoadChecker. Sin fuerzas en el modelo ni en la hoja se avisa «No forces in model».
- Sin verificar en vivo: convención de ejes y signo de `MemberForces` (N = eje local X), comportamiento real de la asociación y de los apoyos en 2024–2027.
