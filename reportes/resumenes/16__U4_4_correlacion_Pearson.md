# U4.4 - Las 21 correlaciones de Pearson

**Jorge Adalberto Zuñiga Oliva - Matrícula 82005 - Grupo 512**

## Método y resultados
Siete variables generan 7x6/2 = 21 parejas distintas. Se usan 4,221 filas del panel demográfico
2000-2022. El archivo usa el nombre real percentage_health; no se sustituye por una columna inexistente.
No hay nulos ni llaves entidad-año duplicadas. Se ordena por valor absoluto y se conserva el signo de r.

| variable_x | variable_y | n_pares | pearson |
|---|---|---|---|
| population | deaths | 4221 | 0.9853 |
| births | deaths | 4221 | 0.9411 |
| population | births | 4221 | 0.9356 |
| births | child_deaths_under_5 | 4221 | 0.8465 |
| deaths | child_deaths_under_5 | 4221 | 0.6885 |
| gdp | life_expectancy | 4221 | 0.6756 |
| population | child_deaths_under_5 | 4221 | 0.6337 |
| percentage_health | life_expectancy | 4221 | 0.2868 |
| child_deaths_under_5 | life_expectancy | 4221 | -0.2417 |
| percentage_health | gdp | 4221 | 0.1934 |
| child_deaths_under_5 | percentage_health | 4221 | -0.1834 |
| child_deaths_under_5 | gdp | 4221 | -0.1713 |
| births | percentage_health | 4221 | -0.1363 |
| births | gdp | 4221 | -0.1236 |
| births | life_expectancy | 4221 | -0.0836 |
| population | percentage_health | 4221 | -0.0697 |
| deaths | percentage_health | 4221 | -0.0592 |
| population | gdp | 4221 | -0.0577 |
| deaths | gdp | 4221 | -0.0533 |
| population | life_expectancy | 4221 | 0.0232 |
| deaths | life_expectancy | 4221 | -0.007 |

![Matriz simétrica de correlaciones](../figuras/U4_4_matriz_pearson.png)

## Revisar el universo antes de interpretar
La mayor intensidad corresponde a población y defunciones. Los conteos comparten tamaño poblacional.
Se contrasta la misma pareja en el panel, un corte temporal y la serie de México:

| universo | n | pearson |
|---|---|---|
| Panel completo | 4221 | 0.9853 |
| Corte 2022 | 184 | 0.9888 |
| México 2000-2022 | 23 | 0.8062 |

## Conclusión y limitaciones
El signo indica dirección; |r| indica intensidad lineal. r cercano a cero no descarta relaciones no lineales.
No se interpreta asociación como causalidad. Países de tamaños diferentes, años repetidos, tendencias y
valores extremos afectan el resultado; las filas del panel no son observaciones independientes.

[Notebook con las 21 parejas, CSV y ejecución](../../U3_1_modelos_ml/notebooks/U4_4_correlacion_Pearson.ipynb).
[Método de pandas](https://pandas.pydata.org/docs/reference/api/pandas.Series.corr.html).
