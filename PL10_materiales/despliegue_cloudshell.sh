#!/bin/bash
# PL10 - Despliegue de la Azure Function desde Azure Cloud Shell (Bash).
# Ejecútalo POR BLOQUES: copia y pega cada bloque en Cloud Shell y comprueba que termina sin errores
# antes de pasar al siguiente. No lo lances de golpe.

# ---------- 1. Variables ----------
# LOC: usa una región permitida en tu suscripción (portal: Policy > Assignments) que admita Flex Consumption.
# ST y APP deben ser únicos en todo Azure. ST: solo minúsculas y números.
 
RG=rg-pl10
LOC=italynorth
ST=stpl10$RANDOM
APP=func-pl10-$RANDOM
echo "Anota estos nombres: grupo=$RG almacenamiento=$ST funcion=$APP"

# Si Cloud Shell se reinicia (caduca tras unos 20 minutos sin actividad) se pierden las variables:
# vuelve a definir RG, LOC, ST y APP con los nombres reales (los ves en el portal).

# ---------- 2. Recursos: grupo, almacenamiento y Function App (plan Flex Consumption, Python 3.11) ----------
# Si Azure da el error RequestDisallowedByAzure, repite con otra región (LOC) permitida en tu suscripción.

az group create -n $RG -l $LOC
az storage account create -n $ST -g $RG -l $LOC --sku Standard_LRS --allow-blob-public-access false
az functionapp create -g $RG -n $APP --storage-account $ST --flexconsumption-location $LOC --runtime python --runtime-version 3.11

# ---------- 3. Identidad administrada y roles sobre el almacenamiento ----------
az functionapp identity assign -g $RG -n $APP
P=$(az functionapp identity show -g $RG -n $APP --query principalId -o tsv)
SID=$(az storage account show -n $ST -g $RG --query id -o tsv)
for R in "Storage Table Data Contributor" "Storage Queue Data Contributor"; do
  az role assignment create --assignee-object-id $P --assignee-principal-type ServicePrincipal --role "$R" --scope $SID
done
ME=$(az ad signed-in-user show --query id -o tsv)
for R in "Storage Table Data Contributor" "Storage Queue Data Contributor"; do
  az role assignment create --assignee-object-id $ME --assignee-principal-type User --role "$R" --scope $SID
done

# Los roles tardan unos minutos en aplicarse: si la primera prueba da AuthorizationPermissionMismatch, espera y reintenta.

# ---------- 4. Ajustes de la aplicación (hazlo antes de desplegar) ----------
# ---------- No pasa nada si los valores son null, Azure CLI oculta los valores de configuración por seguridad cuando devuelve la info ----------
az functionapp config appsettings set -g $RG -n $APP --settings WORKSHOP_SHARED_SECRET=UNIOVI_WORKSHOP_SECRET_2026 STORAGE_ACCOUNT_NAME=$ST

# ---------- Cargar Archivos desde Administración de archivos > Cargar en la propia consola de Cloud Shell ----------

ls -l

# ---------- 5. Desplegar el código ----------
# Antes: con "Administrar archivos > Cargar" de Cloud Shell, sube function_app.py,
# requirements.txt y host.json. Repite ESTE bloque cada vez que cambies function_app.py.
# Pueden aparecer muchos mensajes durante la instalación de dependencias, no rayarse.

rm -f app.zip
zip app.zip function_app.py host.json requirements.txt
az functionapp deployment source config-zip -g $RG -n $APP --src app.zip --build-remote true

# ---------- 6. URL de tu función y prueba rápida ----------
URL="https://$APP.azurewebsites.net/api/workshops/claims/EXP-2026-0045/repair-completed"
echo "$URL"
# La función solo acepta POST: abrir la URL en el navegador (GET) da 404, es normal.
# Prueba rápida: sin cabeceras debe responder 400 "Faltan cabeceras de seguridad" (la primera llamada puede tardar unos segundos).
curl -s -X POST "$URL" -d '{}'; echo

# ---------- 7. Limpieza (T6): elimina todo el grupo de recursos al terminar ----------
az group delete -n $RG --yes --no-wait
