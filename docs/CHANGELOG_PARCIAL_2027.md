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

882 superadas: 544 (`tests`) + 278 (RebarAutomate) + 47 (ClashViewer) + 13 (ElementJoin). El comprobador de nombres
de API da 0 problemas y 0 entradas obsoletas (las 15 entradas de la API analítica están en `pending.txt` para C3).

## Sin verificar en vivo

- B1–B14, A1–A5 y C1 (solo pruebas automáticas y el comprobador de nombres).
- `DWGExportOptions.LayerMapping = "AIA"`: Revit debe aceptar el nombre del estándar; revisar los nombres de capa del DWG.
- Excel real: los `.xlsx` generados se releen con el lector propio, pero no se han abierto en Excel.
- QR: el codificador se decodificó con un lector independiente (84 símbolos, 0 discrepancias); el PNG dibujado por
  WPF no se decodificó y la colocación en el cajetín se probó en 2024.3, no en 2027.
- Compilación con IronPython 2.7 de los archivos nuevos: solo `py_compile` en CPython.

## Pendiente / decisiones

- C3 (API analítica): propuesta de diseño antes de implementar; espera aprobación.
- `C:\Program Files\Autodesk\Revit\Addins\2027\Bibim.Core.addin` no se pudo borrar (requiere administrador).
- Incidencias previas ajenas: `rename_set`/`rename_profile` de SheetExportHub borra el archivo si el nombre nuevo
  es igual al antiguo; `batch_grid_bubbles` de AnnotationSuite usa `End0` para mostrar y ocultar.
- Dos snapshots JSON inválidos (`snapshot_20260509_154605.json` y `..._154614.json`) quedan sin tocar.
