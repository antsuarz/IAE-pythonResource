# PL10 - Receptor del webhook de reparaciones (T3). Código completo y listo para desplegar: léelo entero (T3.1 y T3.2) antes de desplegarlo.
import json
import logging
import math
import os
import uuid
import hmac
import hashlib

import azure.functions as func
import requests
from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.identity import ManagedIdentityCredential
from azure.storage.queue import QueueClient

app = func.FunctionApp()

STORAGE_ACCOUNT = os.environ["STORAGE_ACCOUNT_NAME"]
CREDENTIAL = ManagedIdentityCredential()  # identidad asignada por el sistema de la Function App: sin claves en el código
SHARED_SECRET = os.environ["WORKSHOP_SHARED_SECRET"].encode("utf-8")
CLOSURE_FLOW_URL = os.environ.get("CLOSURE_FLOW_URL", "")  # se completa en la tarea T5

IDEMPOTENCY_TABLE = "IdempotencyKeys"
DLQ_QUEUE_NAME = "dead-letter-queue"
REQUIRED_FIELDS = ("workshopCif", "completionDate", "totalLaborHours", "finalCost", "partsReplaced")


def _idempotency_table():
    service = TableServiceClient(endpoint=f"https://{STORAGE_ACCOUNT}.table.core.windows.net", credential=CREDENTIAL)
    return service.create_table_if_not_exists(IDEMPOTENCY_TABLE)


def _dlq_queue():
    queue = QueueClient(account_url=f"https://{STORAGE_ACCOUNT}.queue.core.windows.net", queue_name=DLQ_QUEUE_NAME, credential=CREDENTIAL)
    try:
        queue.create_queue()
    except ResourceExistsError:
        pass  # la cola ya existe
    return queue


def _json_response(status_code, message, correlation_id, data=None):
    body = {"status": status_code, "message": message, "correlationId": correlation_id}
    if data is not None:
        body["data"] = data
    return func.HttpResponse(json.dumps(body, ensure_ascii=False), status_code=status_code, mimetype="application/json")


# Pieza 1 (T3.2-a): envío a la Dead-Letter Queue de los mensajes que no se pueden procesar
def _reject_to_dlq(correlation_id, reason, raw_body):
    _dlq_queue().send_message(json.dumps({
        "correlationId": correlation_id,
        "reason": reason,
        "body": raw_body.decode("utf-8", errors="replace"),
    }))
    logging.warning(f"[DLQ][{correlation_id}] {reason}: mensaje enrutado a la cola de mensajes muertos")


@app.function_name(name="RepairCompletedWebhook")
@app.route(route="workshops/claims/{claimId}/repair-completed", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)
def repair_completed_webhook(req: func.HttpRequest) -> func.HttpResponse:
    claim_id = req.route_params.get("claimId")
    raw_body = req.get_body()
    signature = req.headers.get("X-Hub-Signature-256", "")
    idempotency_key = req.headers.get("Idempotency-Key")
    correlation_id = req.headers.get("X-Correlation-Id") or str(uuid.uuid4())

    # 1. Cabeceras obligatorias. Aún no sabemos quién llama: no se toca el almacenamiento
    if not idempotency_key or not signature:
        logging.warning(f"[SEGURIDAD][{correlation_id}] Faltan cabeceras de seguridad")
        return _json_response(400, "Faltan cabeceras de seguridad", correlation_id)

    # 2. Verificación criptográfica HMAC-SHA256 (comparación de tiempo constante)
    expected_sig = "sha256=" + hmac.new(SHARED_SECRET, raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        logging.warning(f"[SEGURIDAD][{correlation_id}] Firma HMAC inválida")
        return _json_response(401, "Firma HMAC inválida: acceso denegado", correlation_id)

    # 3. Pieza 2 (T3.2-b): payload bien formado: autenticado pero inservible -> DLQ y 400
    try:
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict) or any(f not in payload for f in REQUIRED_FIELDS):
            raise ValueError("faltan campos obligatorios")
        final_cost = float(payload["finalCost"])
        float(payload["totalLaborHours"])
        if not math.isfinite(final_cost) or not isinstance(payload["partsReplaced"], list):
            raise ValueError("valores fuera del contrato")
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        _reject_to_dlq(correlation_id, f"Payload malformado: {exc}", raw_body)
        return _json_response(400, "Payload malformado", correlation_id)

    # 4. Resultado de negocio
    result = {"claimId": claim_id, "correlationId": correlation_id, "status": "CLOSED_AND_PAID", "finalCost": final_cost}

    # 5. Pieza 3 (T3.2-c): idempotencia atómica: reservar la clave; si ya existía, devolver el resultado guardado
    table = _idempotency_table()
    try:
        table.create_entity({"PartitionKey": "workshop", "RowKey": idempotency_key, "Result": json.dumps(result)})
    except ResourceExistsError:
        existing = table.get_entity(partition_key="workshop", row_key=idempotency_key)
        logging.info(f"[IDEMPOTENCIA][{correlation_id}] Transacción {idempotency_key} ya procesada. Devolviendo ACK sin duplicar.")
        return _json_response(200, "Evento ya procesado previamente", correlation_id, json.loads(existing["Result"]))

    logging.info(f"[NEGOCIO][{correlation_id}] Expediente {claim_id} cerrado con éxito. Orden de pago emitida.")

    # 6. Notifica el cierre al flujo de Microsoft 365 (tarea T5)
    if CLOSURE_FLOW_URL:
        try:
            requests.post(CLOSURE_FLOW_URL, json=result, timeout=5)
        except requests.RequestException as exc:
            logging.warning(f"[M365][{correlation_id}] No se pudo notificar el cierre: {exc}")

    return _json_response(200, "Reparación registrada con éxito", correlation_id, result)
