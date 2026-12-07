import asyncio
import json
import httpx
from camunda_orchestration_sdk import CamundaAsyncClient, ConnectedJobContext, WorkerConfig

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

ESQUEMA = {
    "type": "object",
    "properties": {
        "categoria": {"type": "string", "enum": ["incidencia", "consulta", "queja", "presupuesto"]},
        "urgencia": {"type": "string", "enum": ["alta", "media", "baja"]},
    },
    "required": ["categoria", "urgencia"],
}


async def preguntar_a_qwen(prompt: str) -> dict:
    peticion = {
        "model": "qwen3.6:35b",
        "stream": False,
        "think": False,
        "options": {"temperature": 0},
        "format": ESQUEMA,
        "messages": [{"role": "user", "content": prompt}],
    }
    async with httpx.AsyncClient(timeout=120) as http:
        respuesta = await http.post(OLLAMA_URL, json=peticion)

    texto_json = respuesta.json()["message"]["content"]
    return json.loads(texto_json)


async def handle_clasificar(job: ConnectedJobContext) -> dict:
    texto = job.variables.to_dict().get("texto", "")
    print("Texto recibido:", texto)

    prompt = f"""Clasifica esta solicitud de un cliente.

Categoría:
- incidencia: algo no funciona y hay que arreglarlo.
- consulta: pide información.
- queja: está descontento con el servicio.
- presupuesto: quiere saber cuánto cuesta algo.

Urgencia:
- alta: hay algo parado, se está perdiendo dinero o hay un plazo de hoy o mañana.
- media: hay que atenderlo esta semana.
- baja: puede esperar.

Solicitud: {texto}"""

    resultado = await preguntar_a_qwen(prompt)
    print("Qwen dice:", resultado)
    return resultado


async def main():
    async with CamundaAsyncClient() as client:
        config = WorkerConfig(
            job_type="clasificar",
            job_timeout_milliseconds=120_000,
            max_concurrent_jobs=1,
        )
        client.create_job_worker(config=config, callback=handle_clasificar)
        print("Worker escuchando...")
        await client.run_workers()


asyncio.run(main())