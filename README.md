# Triaje de solicitudes con IA — Camunda 8 + LLM local

Proceso que clasifica automáticamente las solicitudes de clientes (incidencias, consultas, quejas o presupuestos), decide con una **tabla de reglas de negocio (DMN)** si una persona tiene que revisarlas y **escala** las que nadie atiende a tiempo. La orquestación la hace **Camunda 8** y la clasificación un **modelo de IA en local** (Qwen3.6 con Ollama), así que los datos no salen del equipo.

![Diagrama del proceso](img/diagrama.png)

## Cómo funciona

1. Llega una solicitud con la variable `texto`.
2. **Clasificar** (service task): un job worker en Python manda el texto al modelo y devuelve `categoria` y `urgencia`.
3. **Decidir revisión** (business rule task): una tabla DMN decide si hace falta revisión humana y por qué. El resultado se guarda en `decision` (`necesita_revision`, `motivo`).
4. **¿Necesita revisión?** (gateway exclusivo): si `decision.necesita_revision` es verdadero, va a revisión; si no, el proceso termina.
5. **Revisar solicitud** (user task): aparece en Tasklist con un formulario que muestra el texto y la clasificación. El revisor marca si está atendida y deja un comentario.
6. **Escalado**: si nadie completa la revisión en 2 minutos, un temporizador crea la tarea **Escalar a responsable** para el grupo `responsables`, con un formulario que muestra el motivo y pide la acción tomada.

### Tabla de decisión (`decidir-revision`, hit policy *First*)

| categoria | urgencia | necesita_revision | motivo |
|---|---|---|---|
| - | `"alta"` | `true` | Urgencia alta |
| `"queja"` | - | `true` | Queja de cliente |
| - | - | `false` | Gestión automática |

![Formulario de escalado en Tasklist](img/escalado.png)

## Decisiones de diseño

- **La IA clasifica, las reglas deciden.** El modelo solo extrae la categoría y la urgencia. Quién revisa qué lo decide una tabla DMN: la puede cambiar alguien de negocio sin tocar el proceso ni el código, y en Operate queda registrado qué regla se aplicó en cada caso.
- **Hit policy *First*.** Una queja urgente cumple dos reglas a la vez; con *First* gana la primera, de arriba abajo, y la última fila actúa como caso por defecto.
- **Salida estructurada con JSON Schema.** El modelo está obligado a devolver un JSON con valores cerrados (`enum`), así que nunca responde con texto libre ni inventa categorías.
- **Temperatura 0 y categorías definidas en el prompt.** En la primera versión, el mismo texto («mi TPV no funciona») salió una vez como *consulta* y otra como *queja*. Con temperatura 0 y una definición explícita de cada categoría y urgencia, la clasificación pasó a ser correcta y repetible.
- **Temporizador no interrumpible.** El escalado avisa al responsable sin quitarle la tarea al revisor, que puede seguir con ella.
- **Eventos de fin *Terminate*.** En cuanto el revisor o el responsable resuelven la solicitud, la instancia termina y se cancela la otra tarea, así que nunca quedan tareas huérfanas.
- **Un job cada vez** (`max_concurrent_jobs=1`). El modelo corre en una sola GPU; procesar en serie evita saturarla.
- **Camino por defecto en el gateway.** El «No» no lleva condición: si la variable faltara, el proceso no se queda bloqueado.

## Stack

Camunda 8.10 (Camunda 8 Run, Desktop Modeler, Operate, Tasklist) · BPMN · DMN · FEEL · Camunda Forms · Python 3.11 · `camunda-orchestration-sdk` · httpx · Ollama · Qwen3.6 35B-A3B en una RTX 3090

## Cómo ejecutarlo

Requisitos: Camunda 8 Run, Python 3.10 o superior y Ollama con el modelo `qwen3.6:35b`.

1. Arranca Camunda: `c8run start` (Operate en http://localhost:8080/operate, usuario `demo` / `demo`).
2. Despliega con Desktop Modeler, en este orden, los archivos de `bpmn/`: `decidir-revision.dmn`, `form-revision.form`, `form-escalado.form` y `triaje-solicitudes.bpmn`.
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
   Saldrá como incidencia de urgencia alta y aparecerá en Tasklist (http://localhost:8080/tasklist). Si no la completas en 2 minutos, aparecerá también la tarea de escalado.

## Próximos pasos

- **Gestión de errores BPMN** si el modelo no responde (camino alternativo en lugar de incidencia).
- **Respuesta automática** a las consultas de baja urgencia.
- Evaluar la clasificación con un conjunto de solicitudes etiquetadas a mano y comparar modelos.
