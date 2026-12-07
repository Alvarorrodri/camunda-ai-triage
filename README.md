# Triaje de solicitudes con IA — Camunda 8 + LLM local

Proceso que clasifica automáticamente las solicitudes de clientes (incidencias, consultas, quejas o presupuestos) y decide, según su urgencia, si una persona tiene que revisarlas o si se completan sin intervención. La orquestación la hace **Camunda 8** y la clasificación un **modelo de IA en local** (Qwen3.6 con Ollama), así que los datos no salen del equipo.

![Diagrama del proceso](img/diagrama.png)

## Cómo funciona

1. Llega una solicitud con la variable `texto`.
2. **Clasificar** (service task): un job worker en Python manda el texto al modelo y devuelve dos variables, `categoria` y `urgencia`.
3. **¿Urgente?** (gateway exclusivo): si `urgencia = "alta"`, la solicitud va a revisión humana; si no, el proceso termina.
4. **Revisar solicitud** (user task): aparece en Tasklist con un formulario que muestra el texto y la clasificación de la IA. La persona marca si está atendida y deja un comentario (`aprobado`, `comentario`).

![Formulario de revisión en Tasklist](img/formulario.png)

## Decisiones de diseño

- **La IA clasifica, el proceso decide.** El modelo solo extrae la categoría y la urgencia. Por dónde sigue la solicitud lo decide el gateway con una condición FEEL visible en el diagrama, así que la regla de negocio es auditable y se puede cambiar sin tocar el código.
- **Salida estructurada con JSON Schema.** El modelo está obligado a devolver un JSON con dos campos y valores cerrados (`enum`), así que nunca responde con texto libre ni inventa categorías. Una sola llamada devuelve los dos datos.
- **Temperatura 0 y categorías definidas en el prompt.** En la primera versión, el mismo texto («mi TPV no funciona») salió una vez como *consulta* y otra como *queja*. Con temperatura 0 y una definición explícita de cada categoría y nivel de urgencia, la clasificación pasó a ser correcta y repetible.
- **Un job cada vez** (`max_concurrent_jobs=1`). El modelo corre en una sola GPU; procesar las solicitudes en serie evita saturarla.
- **Revisión humana solo en lo urgente** (*human-in-the-loop*). Lo crítico lo supervisa una persona; lo rutinario se resuelve de forma automática.

## Stack

Camunda 8.10 (Camunda 8 Run, Desktop Modeler, Operate, Tasklist) · Python 3.11 · `camunda-orchestration-sdk` · httpx · Ollama · Qwen3.6 35B-A3B en una RTX 3090

## Cómo ejecutarlo

Requisitos: Camunda 8 Run, Python 3.10 o superior y Ollama con el modelo `qwen3.6:35b`.

1. Arranca Camunda: `c8run start` (Operate en http://localhost:8080/operate, usuario `demo` / `demo`).
2. Despliega con Desktop Modeler `bpmn/form-revision.form` y `bpmn/triaje-solicitudes.bpmn`.
3. Instala las dependencias y arranca el worker:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   pip install -r requirements.txt
   python worker.py
   ```
4. Lanza una instancia desde el Modeler con las variables:
   ```json
   {"texto": "Hola, mi TPV no funciona desde esta mañana"}
   ```
   Saldrá como incidencia de urgencia alta y aparecerá en Tasklist (http://localhost:8080/tasklist).

## Próximos pasos

- Pasar la regla de urgencia a una **tabla de decisión DMN**, editable por negocio.
- **Temporizador de escalado** en la revisión humana si nadie la atiende a tiempo.
- **Gestión de errores BPMN** si el modelo no responde.
- Evaluar la clasificación con un conjunto de solicitudes etiquetadas a mano.
