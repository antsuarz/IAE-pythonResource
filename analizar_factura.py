import os
from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest

endpoint = os.environ.get("DOCUMENT_INTELLIGENCE_ENDPOINT")
key = os.environ.get("DOCUMENT_INTELLIGENCE_KEY")

client = DocumentIntelligenceClient(endpoint=endpoint,credential=AzureKeyCredential(key))

with open("factura_ejemplo.pdf", "rb") as f:
    poller = client.begin_analyze_document(
        model_id="prebuilt-invoice",
        body=AnalyzeDocumentRequest(bytes_source=f.read())
    )
    
result = poller.result()

for invoice in result.documents:
    vendor_name = invoice.fields.get("VendorName")
    total = invoice.fields.get("InvoiceTotal")
    print(f"Taller: {vendor_name.get('valueString')} (Confianza: {vendor_name.confidence})")
print(f"Total: {total.get('valueCurrency', {}).get('amount')} €")