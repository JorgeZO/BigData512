# U3.3 - Series y red neuronal

**Jorge Adalberto Zuñiga Oliva - Matrícula 82005 - Grupo 512**

## Pregunta y procedimiento
Se estudia esperanza de vida con seis entradas contemporáneas en 4,221 registros de 186 entidades,
2000-2022. Para México se muestran 23 años, variación anual, media móvil y persistencia.
Se ajustan una regresión lineal y una red 6-16-8-1 con escalado de X y del objetivo de la red.
Los modelos usan todas las filas: las estimaciones históricas son descriptivas; no son una evaluación independiente.

![Serie de México](../figuras/U3_3_serie_mexico.png)

## Estimaciones históricas
La regresión combina entradas de forma lineal; la red añade transformaciones no lineales.
Las diferencias de sus curvas no bastan para declarar un modelo ganador en años nuevos.

![Modelos sobre registros usados para ajustar](../figuras/U3_3_modelos_mexico.png)

## Escenarios de 2023
Se parte de las entradas de México en 2022. El escenario de indicadores reduce defunciones y muertes
menores de cinco años 5%, y aumenta salud/PIB 5%. El tercero cambia solo el PIB 10%.

| escenario | lineal | red |
|---|---|---|
| Constante | 72.024 | 75.478 |
| Cambio de indicadores | 72.664 | 76.373 |
| Solo PIB +10% | 72.525 | 75.751 |

Las salidas están en años de vida. Son consultas bajo supuestos; no representan efectos causales ni
pronósticos automáticos. Cambiar el año sin cambiar las seis entradas no cambia una predicción.

## Referencia externa y conclusión
OWID/ONU distingue históricos hasta 2023 y proyecciones desde 2024. La proyección de esperanza
de vida no proporciona las seis entradas futuras; no se emplea como objetivo para entrenar.
Para evaluar desempeño futuro se necesitan años reservados y líneas base; U3.4 desarrolla esa etapa.

[Notebook con código, respuestas y ejecución](../../U3_1_modelos_ml/notebooks/U3_3_series_red_neuronal.ipynb).
[Fuente OWID](https://ourworldindata.org/grapher/life-expectancy-at-birth-including-the-un-projections).
