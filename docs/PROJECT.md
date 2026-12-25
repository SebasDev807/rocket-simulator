# Simulador de cohetes

Aplicación de escritorio en Python para diseñar cohetes pequeños, simular su vuelo y comparar configuraciones antes de construirlos o lanzarlos. Admite dos tipos de propulsión:

- **Agua:** una botella con agua y aire comprimido.
- **Combustible sólido:** un motor descrito por su curva de empuje, del catálogo o propio.

Sirve para responder preguntas como estas:

- ¿Cuánta agua y cuánta presión dan más altura?
- ¿Qué motor conviene para este cohete y esta carga útil?
- ¿Es estable? ¿Cuánto contrapeso necesita o qué alerones le van mejor?
- ¿Dónde caería con viento o con la guía inclinada?

## Qué permite hacer

### Diseñar el cohete

- Definir fuselaje, ojiva, contrapeso y alerones, además de la carga útil en el modo sólido.
- Elegir alerones trapezoidales, rectangulares, delta, delta recortada o en flecha. Cada tipo carga medidas de ejemplo que se pueden modificar.
- Escribir cada dato en la unidad preferida (por ejemplo, bar, psi o kPa).
- Ver un boceto con el centro de gravedad (CG), el centro de presión (CP) y el margen de estabilidad. El CG y el CP se muestran medidos desde la punta: margen = (CP − CG) / diámetro exterior.

### Probar modelos de ejemplo

El menú «Ejemplos» carga un cohete completo y lo simula. Son diseños inventados, no modelos comerciales, con el CG por delante del CP. El margen de los sólidos está entre 1 y 2 calibres durante todo el ascenso; el de los de agua, al despegar, y aumenta mientras expulsan el agua.

| Agua | Botella | Presión | Altura simulada |
| --- | --- | --- | --- |
| Gota Veloz | 1 L | 5 bar | 29 m |
| Delfín | 2 L | 6 bar | 34 m |
| Géiser | 2 L | 6 bar | 41 m |
| Tsunami | 3 L | 7 bar | 50 m |

| Combustible sólido | Motor |
| --- | --- |
| Chispa | Estes A8 |
| Colibrí | Estes B6 |
| Halcón | Estes C6 |
| Mensajero | Estes C11 |
| Centella | Estes D12 |
| Cóndor | Estes F15 |
| Relámpago | AeroTech F67W |
| Supersónico | Jaguar I Supersonic |

### Elegir o crear un motor sólido

- Usar un motor del catálogo. Los de Estes y AeroTech llevan datos publicados en ThrustCurve.org; el Jaguar I Supersonic es un motor propio con su curva medida.
- Escribir la curva de empuje punto por punto o importarla desde un CSV.
- Consultar el impulso total, la clase, el empuje máximo, la duración y el impulso específico.

### Analizar el vuelo

- Altura, velocidad y aceleración máximas, y duración del ascenso con empuje.
- Gráficas de altura, velocidad, aceleración, CG, y empuje y peso a lo largo del tiempo.
- Trayectoria desde el despegue hasta la caída sin paracaídas, según el ángulo, la guía y el viento.
- Pasos por Mach 1, si el cohete los alcanza.
- Un cursor sobre las gráficas que muestra los valores de cada instante y actualiza el boceto.

### Detectar problemas

La ventana avisa, sin impedir la simulación, si:

- el margen de estabilidad es menor que 1 calibre;
- hay demasiada agua para despegar de inmediato;
- el motor del catálogo no cabe en el cuerpo.

## Cómo usarlo

Requiere Python 3.14 o posterior, con Tkinter para la ventana.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

1. Elige «Cohete de agua» o «Combustible sólido».
2. Carga un cohete del menú «Ejemplos» o escribe tus datos.
3. Pulsa «Simular» y revisa el resumen, las gráficas y los avisos.
4. Cambia un solo dato, vuelve a simular y compara.

### Desde la consola

Simula el cohete sólido predeterminado con la curva de un CSV. `--guardar` escribe las gráficas en un PNG en lugar de abrir una ventana.

```bash
.venv/bin/python main.py --curva data/ejemplo_sintetico.csv
.venv/bin/python main.py --curva data/ejemplo_sintetico.csv --guardar vuelo.png
```

El CSV empieza con `time_s,thrust_n` o `tiempo_s,empuje_n`, en segundos y newtons. El tiempo empieza en cero y siempre aumenta; el empuje no puede ser negativo y termina en cero. `data/ejemplo_sintetico.csv` es una curva inventada.

## Qué tiene en cuenta el modelo

- La masa y el CG cambian mientras sale el agua o se quema el propelente.
- La resistencia del aire depende de la velocidad, la altura y el número de Mach.
- El CP se calcula con las ecuaciones de Barrowman.

## Limitaciones

Los resultados son estimaciones: sirven para comparar diseños, no garantizan el comportamiento de un vuelo real ni sustituyen las medidas de seguridad.

- El resumen y las gráficas, salvo «Trayectoria», suponen un ascenso vertical sin viento.
- La trayectoria trata el cohete como un punto que se orienta al instante contra el aire, así que exagera el giro hacia el viento a baja velocidad.
- El lanzamiento se supone al nivel del mar.
- El coeficiente de resistencia lo indica el usuario: cambiar los alerones no lo modifica. Su aumento cerca de Mach 1 es aproximado.
- No se simulan paracaídas ni la resistencia estructural del cohete o de la botella.

## Organización del código

| Carpeta | Contenido |
| --- | --- |
| `simulation/` | Física del vuelo, atmósfera, estabilidad, alerones, Mach y trayectoria |
| `propulsion/` | Modelos de agua y sólido, catálogo de motores y ejemplos |
| `interface/` | Ventana, tabla de la curva y bocetos |
| `visualization/` | Gráficas |
| `data/` | Curvas de empuje en CSV |
| `tests/` | Pruebas automáticas |

Para ejecutar las pruebas:

```bash
.venv/bin/python -m unittest
```
