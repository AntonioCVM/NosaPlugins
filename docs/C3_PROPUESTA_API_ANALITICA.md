# C3 — Propuesta de diseño: API analítica (Revit 2024–2027)

Estado: **propuesta, sin implementar**. Espera la aprobación del usuario.

## 1. Problema

Desde Revit 2023 el modelo analítico es un conjunto de elementos propios (`AnalyticalMember`, `AnalyticalPanel`…) y
ya no una vista del elemento físico. Cuatro herramientas siguen llamando a la API antigua, que no existe en 2024–2027
(`GetAnalyticalModel`, `AnalyticalModelStick`, `GetAnalyticalModelBoundaryConditions`, `GetReactions`, `GetReleases`,
`HasSupport`, `GetRestraintCondition`, `StructuralReactionType`). Hoy cada llamada falla, se registra con
`log_swallowed` y la herramienta devuelve vacío: no hay datos analíticos en ningún informe. Son las 15 entradas de
`tools/api_surface/pending.txt`.

| Herramienta | Archivo | Qué necesita del modelo analítico |
|---|---|---|
| PilecapLoadChecker | `lib/logic.py:157` `get_analytical_loads` | Carga axial (N) por encepado, desde reacciones en los apoyos |
| PileMaster (informe) | `lib/logic_report.py:123` | Si el pilote tiene apoyo/restricción en sus nodos |
| QAHub — salud analítica | `model_health/logic_analytical_health.py:159,304` | Pilares/vigas con modelo analítico, apoyos y articulaciones (releases) |
| QAHub — cargas de cimentación | `model_health/logic_foundation_loads.py:73` | Igual que PilecapLoadChecker |

## 2. Lo que ofrece la API nueva (comprobado en `revit_api_2024_2027.json.gz`, presente en las 4 versiones)

- `AnalyticalMember` (barras: pilares, vigas, tirantes): `GetCurve()`, `StructuralRole`, `GetReleaseType(selector)`,
  `GetReleaseConditions(selector)`, `SectionTypeId`, `GetMemberForces`.
- `AnalyticalPanel` (losas, muros): `GetOuterContour()`, `Thickness`, `GetAnalyticalOpeningsIds()`.
- `AnalyticalToPhysicalAssociationManager.GetAnalyticalToPhysicalAssociationManager(doc)`:
  `GetAssociatedElementId(físico)`, `GetAssociatedElementIds(...)`, `HasAssociation(...)`. Es el puente físico → analítico
  que sustituye a `el.GetAnalyticalModel()`.
- `BoundaryConditions` (apoyos): `GetBoundaryConditionsType()`, `HostElementId`, `Point`, `GetCurve()`, `Preset`.
- Enums: `AnalyticalFixityState` (Fixed / Released / Spring), `AnalyticalSupportType`, `AnalyticalElementSelector`
  (StartOrBase / EndOrTop / Whole).

**Sin equivalente en la API 2024–2027:** `GetReactions`. Revit no calcula reacciones; las daba el modelo analítico antiguo
a partir de cargas ya aplicadas. `GetMemberForces` solo devuelve valores que alguien escribió con `SetMemberForces`
(normalmente un programa de cálculo). Por tanto, **PilecapLoadChecker y la carga de cimentación de QAHub no pueden
seguir obteniendo N de la misma forma.** Hay que decidirlo (sección 4).

## 3. Diseño propuesto

Un único módulo compartido `lib/nosa_utils/analytical.py`, con funciones puras sobre la API nueva. Ningún módulo de
herramienta vuelve a tocar `GetAnalyticalModel`. Todas las excepciones inesperadas se registran con `log_swallowed`
(regla del usuario: ningún `AttributeError` silencioso).

```
analytical_for(doc, element)            -> AnalyticalElement | None        # vía AnalyticalToPhysicalAssociationManager
analytical_members(doc, elements)       -> {physical_id: AnalyticalMember} # una sola consulta, sin bucle por elemento
supports_on(doc, analytical)            -> [BoundaryConditions]            # por HostElementId / proximidad al curve
has_support(doc, analytical)            -> bool
end_release(analytical, end)            -> 'Fixed' | 'Released' | 'Spring' | None   # GetReleaseType(selector)
member_forces(analytical)               -> dict | None                     # GetMemberForces; None si no hay datos escritos
```

Detalles de implementación:
- Manager obtenido una vez por llamada de herramienta y pasado por parámetro (rendimiento: sin `GetElement` por elemento).
- `end` usa `AnalyticalElementSelector.StartOrBase / EndOrTop`; `has_support` por `HostElementId` de los `BoundaryConditions`
  del documento, indexados una vez en un diccionario.
- Los módulos de herramienta solo cambian las llamadas; sus resultados (`dict`) no cambian de forma.
- `tools/check_api_names.py` ya valida los nombres nuevos contra la API 2024–2027; las 15 entradas de `pending.txt`
  se eliminan al terminar.

### Cambios por herramienta

1. **QAHub salud analítica**: `analytical_for` + `end_release` + `has_support`. Es la migración directa; recupera datos reales.
2. **PileMaster informe**: columna de apoyo con `has_support` sobre el analítico asociado al pilote. Si el pilote no tiene
   analítico asociado, la celda dice "no analytical model" (hoy sale vacía sin explicación).
3. **PilecapLoadChecker** y **QAHub cargas de cimentación**: dependen de la decisión de la sección 4.

## 4. Decisión que necesito de ti: de dónde sale la carga N

| Opción | Qué hace | Pros | Contras |
|---|---|---|---|
| **A (recomendada)** | Leer `GetMemberForces` de los `AnalyticalMember` que llegan al encepado; si no hay, avisar "no forces in model" y permitir **introducir N a mano o importarla de Excel** (el lector `.xlsx` ya existe) | Honesta; usa solo API real; reutiliza el Excel de C2 | Hace falta que alguien cargue los valores |
| B | Sumar cargas puntuales/lineales (`PointLoad`, `LineLoad`) alojadas en el encepado | Funciona sin programa de cálculo | Solo cargas de usuario, no reacciones; puede inducir a error |
| C | Dejar las dos herramientas con aviso claro de "no disponible" y quitar la columna | Mínimo trabajo | Pierdes funcionalidad (regla: no quitar sin preguntar) |

Con A, el semáforo de capacidad (`_load_semaphore`) y las reglas siguen igual; solo cambia la procedencia de N.

## 5. Riesgos

- Muchos modelos tienen el analítico desactivado (`DisableAnalyticalModelCB`) o sin asociar: las herramientas deben decir
  cuántos elementos no tienen analítico, no devolver ceros.
- Pilotes y zapatas pueden no tener `AnalyticalMember` propio; el apoyo suele ser un `BoundaryConditions` o un
  `AnalyticalNodeData` en el pilar. La búsqueda por proximidad puede dar falsos positivos si hay varios elementos a poca distancia.
- `GetMemberForces` y las clases de apoyo pueden devolver valores distintos entre 2024 y 2027; se prueba en ambos.

## 6. Qué se puede y no se puede verificar en vivo

- **Sí:** que los nombres existen en 2024–2027 (comprobador automático, ya hecho para esta lista); crear/consultar analítico
  en el modelo de prueba "Rebar test 2024" y "Rebar test 2026" con rvt-mcp (en copias, sin guardar); medir cuántos
  pilares/vigas/pilotes tienen analítico asociado.
- **Pruebas automáticas:** `analytical.py` con dobles de prueba (asociación presente/ausente, release por extremo, sin apoyos).
- **No verificable:** reacciones reales de un cálculo, porque el modelo de prueba no contiene resultados de un programa
  externo; y 2025 y 2027 si no se arranca esa instancia.

## 7. Plan si apruebas

1. `lib/nosa_utils/analytical.py` + tests (un commit).
2. QAHub salud analítica y PileMaster informe (un commit cada uno), con cifras antes/después en el modelo de prueba.
3. PilecapLoadChecker y QAHub cargas, según la opción elegida (un commit).
4. Vaciar `pending.txt` y actualizar el CHANGELOG.

**Pendiente de ti:** aprobar el diseño y elegir A, B o C para la carga N.
