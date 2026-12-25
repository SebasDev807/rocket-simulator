# Simulador de cohetes

Aplicación de escritorio en Python para diseñar cohetes pequeños, simular su ascenso y comparar configuraciones antes de construirlos. Admite dos tipos de propulsión:

- **Agua:** una botella con agua y aire comprimido.
- **Combustible sólido:** un motor del catálogo (Estes, AeroTech o propio) o una curva de empuje escrita a mano o importada desde un CSV.

## Funciones

- Diseño del fuselaje, la ojiva, los alerones, el contrapeso y la carga útil, con cada dato en la unidad que prefieras.
- Boceto con el centro de gravedad, el centro de presión (Barrowman) y el margen de estabilidad en calibres.
- Altura, velocidad y aceleración máximas, con gráficas a lo largo del tiempo y un cursor interactivo.
- Trayectoria en dos dimensiones según el ángulo, la guía y el viento.
- Resistencia del aire corregida con la altura (atmósfera estándar) y el número de Mach.
- Avisos de inestabilidad, exceso de agua o motor que no cabe en el cuerpo.
- Menú «Ejemplos» con cohetes estables listos para simular.

## Instalación

Requiere Python 3.14 o posterior, con Tkinter.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Uso

```bash
.venv/bin/python main.py                                    # ventana con ambos modos
.venv/bin/python main.py --curva data/ejemplo_sintetico.csv # motor sólido desde un CSV
.venv/bin/python main.py --curva data/ejemplo_sintetico.csv --guardar vuelo.png
```

El CSV empieza con `time_s,thrust_n` o `tiempo_s,empuje_n` (segundos y newtons). `data/ejemplo_sintetico.csv` es una curva inventada.

## Ejecutable

`rocket-sim.spec` construye un ejecutable de un solo archivo con [PyInstaller](https://pyinstaller.org) (probado con la 6.22.3). Solo funciona en el sistema donde se construye: para Windows o macOS hay que construirlo allí.

```bash
.venv/bin/python -m pip install pyinstaller
.venv/bin/pyinstaller --noconfirm rocket-sim.spec
dist/rocket-sim                                             # mismas opciones que main.py
```

## Pruebas

```bash
.venv/bin/python -m unittest
```

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `simulation/` | Física del vuelo, atmósfera, estabilidad, alerones, Mach y trayectoria |
| `propulsion/` | Modelos de agua y sólido, catálogo de motores y ejemplos |
| `interface/` | Ventana, tabla de la curva y bocetos |
| `visualization/` | Gráficas |
| `data/` | Curvas de empuje en CSV |
| `tests/` | Pruebas automáticas |

## Limitaciones

Los resultados son estimaciones para comparar diseños: no garantizan el comportamiento de un vuelo real ni sustituyen las medidas de seguridad. El resumen supone un ascenso vertical desde el nivel del mar, y no se simulan paracaídas.

Más detalles en [docs/PROJECT.md](docs/PROJECT.md).

## Licencia

[MIT](LICENSE).
