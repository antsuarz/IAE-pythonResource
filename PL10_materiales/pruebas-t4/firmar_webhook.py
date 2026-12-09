"""PL10 - T4. Hace de "taller": calcula la firma HMAC-SHA256 de un cuerpo para la cabecera X-Hub-Signature-256.

No es lo que se evalúa: solo sirve para generar peticiones de prueba con una firma válida.

Uso:
    python firmar_webhook.py cuerpo.json
Imprime la firma (sha256=...) para pegarla en la cabecera X-Hub-Signature-256 de tu petición.
"""
import hashlib
import hmac
import sys

SECRET = b"UNIOVI_WORKSHOP_SECRET_2026"  # debe coincidir con WORKSHOP_SHARED_SECRET de tu Function

if len(sys.argv) != 2:
    sys.exit("Uso: python firmar_webhook.py cuerpo.json")

body = open(sys.argv[1], "rb").read()  # lee el fichero tal cual, byte a byte (la firma depende de cada byte)
print("sha256=" + hmac.new(SECRET, body, hashlib.sha256).hexdigest())
