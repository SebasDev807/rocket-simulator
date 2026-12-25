# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Proyecto

Simulador en Python de cohetes en ascenso vertical, con dos tipos de propulsión:

- **Agua** (aire comprimido): modo predeterminado de la ventana.
- **Combustible sólido**: usa la curva de empuje en CSV de un motor comercial (en la ventana o con `--curva`).

Las dependencias están fijadas en `pyproject.toml` y en `requirements.txt` (mantén ambos iguales) y se instalan en el entorno virtual `.venv/`. Las pruebas usan `unittest`. No hay linter configurado.

Este es un proyecto Python independiente. Las reglas de `/home/sebastian/Desktop/CLAUDE.md` específicas del juego Phaser/TypeScript (barrels, TSDoc, sprites) no aplican aquí.

## Comandos

```bash
python3 -m venv .venv                                      # crear el entorno (Python 3.14), solo si no existe
.venv/bin/python -m pip install -r requirements.txt        # instalar dependencias
.venv/bin/python main.py                                   # ventana con ambos modos
.venv/bin/python main.py --curva data/ejemplo_sintetico.csv  # combustible sólido
MPLBACKEND=Agg .venv/bin/python main.py --curva data/ejemplo_sintetico.csv --guardar out.png  # sin ventana, guarda el PNG
.venv/bin/python -m unittest                               # todas las pruebas
.venv/bin/python -m unittest tests.test_water              # un solo módulo de pruebas
```

Para verificar un refactor sin cambios de comportamiento, compara la salida de consola y el PNG (`cmp`) antes y después: deben ser idénticos. Genera ambos PNG con `.venv`: el matplotlib del sistema produce una imagen distinta aunque los datos sean iguales.

## Arquitectura

- `main.py`: sin opciones abre la ventana; con `--curva` simula un motor sólido, muestra el resumen y la gráfica (o la guarda con `--guardar`).
- `simulation/atmosphere.py`: atmósfera estándar (ISA). `get_air` da la densidad relativa y la velocidad del sonido a una altura.
- `simulation/flight.py`: física compartida (`G`, `get_drag_factor`, `get_drag_ratio`, `acceleration`, `apogee`, `coast_to_apogee`). No depende de `propulsion/`. El Cd y la densidad del formulario valen a baja velocidad y en el lanzamiento, que se supone al nivel del mar; `get_drag_ratio` los corrige con el Mach y la altura, y lo usan ambos modos y la trayectoria. La curva `DRAG_RISE_*` es genérica y aproximada, no medida.
- `simulation/balance.py`: centro de gravedad sin agua (`get_dry_cg`) y centro de presión (`get_cp`, ecuaciones de Barrowman) a partir del fuselaje, la ojiva y los alerones. También da el margen de estabilidad. La ojiva puede ser tangente (agua) o cónica (sólido). Los datos opcionales valen `None`; si falta alguno, el resultado es `nan` y `get_missing_cg_data`/`get_missing_cp_data` indican cuál.
- `simulation/fins.py`: tipos de alerones. `WATER_FINS` y `SOLID_FINS` dan medidas de ejemplo en diámetros del cuerpo; `get_fin_type` reconoce el tipo por la forma, sin importar el tamaño. Todos son trapecios, para que valga `get_cp`: no hay elípticos. El tipo no cambia el Cd.
- `simulation/mach.py`: número de Mach de un `FlightResult` (`get_mach`) y sus pasos por Mach 1 (`get_mach_crossings`), con la velocidad del sonido a cada altura. `draw_curve` los señala en las gráficas de velocidad y de altura, también con `--curva`. «Trayectoria» usa los de su propio cálculo en dos dimensiones, con la rapidez respecto al aire (`get_trajectory_mach_crossings`), así que difieren un poco. `draw_mach_crossings` dibuja los puntos y el resumen de «Velocidad» y «Trayectoria».
- `simulation/trajectory.py`: recorrido en dos dimensiones para la pestaña «Trayectoria», del despegue a la caída sin paracaídas (`simulate_trajectory`). Toma el empuje y la masa del `FlightResult` y las condiciones de `Launch` (ángulo, guía y viento). Es una masa puntual que se orienta al instante contra el aire, así que exagera el giro hacia el viento a baja velocidad. Con 0° y sin viento reproduce el ascenso vertical. Las demás gráficas y el resumen siguen siendo del modelo vertical 1D. `Trajectory` da además el punto más cercano al cursor y el ángulo respecto a la vertical.
- `simulation/models.py`: `FlightResult`, el resultado que devuelven ambos modos y reciben las funciones de `visualization/plots.py`.
- `propulsion/water.py`: `WaterRocket` y `simulate_water`.
  - El estado es `(altura, velocidad, sqrt(P - P_amb))`. Se integra la raíz de la sobrepresión para que el equilibrio con el ambiente sea un cruce por cero detectable sin singularidad.
  - `dry_mass_kg` incluye la ojiva y los alerones, pero no el contrapeso. Para el peso y el vuelo usa siempre `empty_mass_kg`, que lo suma una sola vez.
  - El empuje termina con `water_depleted`, `pressure_equalized` o `apogee`. Si el cohete sigue subiendo, continúa `coast_to_apogee` con la masa final.
  - Un cohete sobrecargado espera en la plataforma mientras expulsa agua. `liftoff_time` es 0 (inmediato), positivo (tardío) o `None` (no despega); el tiempo cero es la apertura de la boquilla.
  - El instante de fin de empuje se repite a propósito, para conservar el salto de aceleración en la gráfica.
- `propulsion/solid.py`: `SolidRocket`, `SolidDesign` y `simulate_solid`.
  - `SolidDesign` describe los componentes (ojiva cónica, alerones, carga útil, contrapeso y motor, que termina en la base y pesa en su punto medio). `get_solid_rocket` lo reduce a las masas totales y al CG que usa la simulación; `get_solid_cp` da el CP.
  - Se integra cada tramo entre muestras de la curva por separado, para no saltarse picos de empuje.
  - La masa y el CG varían linealmente durante la curva. Si falta algún CG (`None`), su serie es `nan`. El tiempo cero del resultado es el despegue, no el encendido.
- `propulsion/thrust_csv.py`: `read_thrust_curve` lee el CSV y `validate_thrust_curve` valida cualquier curva, venga de donde venga.
- `propulsion/motor_catalog.py`: lee `motores.json` y calcula impulso, clase e impulso específico.
  - Las curvas y masas del catálogo son datos publicados (ThrustCurve.org, con su enlace en cada motor). No inventes ni estimes motores. Un motor propio, como «Jaguar I Supersonic» (datos de Sebastián), lleva `source_url` y `certified_impulse_ns` en `null`; su curva medida se recortó en el cruce por cero (2.434 s), porque el empuje negativo no es válido. El punto (0, 0) se añade porque el formato RASP lo omite.
  - La masa tras la combustión es la cargada menos la del propelente.
- `propulsion/examples.py`: cohetes de ejemplo estables, con nombres y medidas inventados: `WATER_EXAMPLES` y `SOLID_EXAMPLES` (uno por motor del catálogo). Las masas del motor se toman del catálogo (`get_example_design`). Las pruebas exigen entre 1 y 2 calibres (los sólidos, en todo el ascenso; los de agua, en su mínimo) y que el motor quepa; los de agua deben subir entre 20 y 75 m. El menú «Ejemplos» de la ventana los carga y los simula (`load_example`), sin cambiar el lanzamiento, y muestra su nombre hasta que se edita el cohete.
- `visualization/plots.py`: `draw_trajectory` usa la misma escala en ambos ejes. `CURVES` define las cuatro curvas y `draw_curve` dibuja una con su cursor interactivo. `draw_forces` compara empuje y peso (solo en la ventana).
  - `plot_results` (modo `--curva`) reúne las cuatro y devuelve la figura sin mostrarla ni guardarla.
- `interface/water_app.py`: ventana de Tkinter que abre `main.py` por defecto, con un selector de agua o combustible sólido. `sessions` guarda un `ModeSession` por modo (última configuración válida y último vuelo), así que al alternar se restauran la curva, el resumen y el boceto; dura lo que la ventana abierta. `session`, `rocket`, `result` y `sketch` son los del modo visible. `form_rocket` es la configuración del formulario visible, o `None` si no es válida. En el modo sólido, el catálogo, la tabla y el CSV importado llenan la misma tabla (`CurveTable`), y solo de ella sale la curva que se valida (`build_curve`) y se simula. Los motores del catálogo son de solo lectura; `custom_motor` guarda lo escrito a mano mientras se consultan. Importar un CSV no conserva las masas del catálogo, porque son de otro motor. `form_rocket` es aquí un `SolidDesign`. Se avisa, antes y después de simular y sin impedirlo, si el motor del catálogo no cabe en el cuerpo (`get_fit_warning`); de un motor propio escrito a mano no se conoce el diámetro. Tras simular se avisa, en ambos modos, si el margen de estabilidad es menor que 1 calibre: en el sólido, con el motor cargado; en el de agua, el menor desde el despegue (`get_lowest_margin`), porque cambia mientras sale el agua. La ventana se abre con `INITIAL_EXAMPLE`, que es estable; los valores por defecto de `WaterRocket` son inestables hasta que expulsan casi toda el agua y solo los usan las pruebas (`load_demo_rocket`) y los datos ausentes. Avisa si el agua supera `get_liftoff_water_limit`, pero permite simular el cohete sobrecargado. La altura y la velocidad máximas del resumen llevan selector de unidad (`METRIC_UNITS`), común a ambos modos y solo visual. Las pestañas comparten un lienzo y redibujan el último `FlightResult` sin volver a simular. `UnitInput` convierte cada campo a la unidad de `WaterRocket` (todos los que tienen dimensiones llevan selector: presión en bar, psi o kPa; presión atmosférica también en Pa o atm; volúmenes en L o mL; densidad en kg/m³ o g/cm³; longitudes y diámetros en mm, cm o m; masa en g o kg) y conserva el valor exacto aunque se muestre redondeado; la presión atmosférica la suma el modelo.
  - El boceto sigue el cursor de cualquier pestaña con el último vuelo simulado. Sin cursor muestra la configuración del formulario, aunque no se haya simulado o tenga 0 L de agua (`validate_configuration` la admite; `validate_rocket`, que exige agua, es para simular). Si el formulario ya no corresponde al vuelo, la gráfica se titula «Última simulación válida».
- `interface/curve_table.py`: `CurveTable`, tabla de puntos editable celda a celda, que aplica los cambios mientras se escriben.
- `interface/rocket_sketch.py`: `RocketSketch` (agua) y `SolidRocketSketch` (sólido), bocetos del mismo tamaño fijo, con los alerones dibujados según su forma real (`show_fins`) y los marcadores del CP y del CG, el contrapeso, el peso, el diámetro y el margen de estabilidad en calibres (`show_margin`). El sólido añade el motor.
- `data/`: curvas de empuje. `ejemplo_sintetico.csv` es inventada y no corresponde a ningún motor real.

Los parámetros usan unidades SI, salvo `bottle_volume_l`, `water_volume_l` (litros) y `gauge_pressure_bar`. Las posiciones se miden desde la base (la salida de agua en `WaterRocket`), no desde la punta. Solo al mostrar el CG y el CP (boceto, gráfica «CG» y consola) se convierten a distancia desde la punta: así, estable significa CG < CP, aunque internamente sea CG > CP. Las simulaciones validan los parámetros y lanzan `ValueError`/`RuntimeError` con mensajes en español.

## Convenciones

- Identificadores en inglés; comentarios, mensajes de error, textos de gráficas y la opción de CLI `--guardar` en español.
- Los parámetros `_time` sin usar en las funciones de `solve_ivp` son obligatorios por la firma de SciPy.
- Documenta en español cada módulo, clase y función (también las internas) con docstrings; usa `Args`, `Returns` y `Raises` cuando aporten, e indica las unidades.
