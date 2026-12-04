# HT09 – Desarrollo e integración de agentes inteligentes empresariales con Microsoft Foundry

- **Proyecto:** GOOTWORK AI HUB
- **Empresa simulada:** GootWork S.A.C.
- **Estudiante:** Adriel Vergaray Galvez
- **Institución:** SENATI
- **Curso:** AI-900T00 – Conceptos Básicos de IA de Microsoft Azure
- **Semana:** 14 · **Operación:** HO-07 Crear un bot · **Actividad:** HT09

---

## 1. Introducción

El presente informe documenta el análisis, diseño, implementación y validación de **GOOTWORK AI HUB**, una aplicación web empresarial desarrollada en Python (Flask), SQLite3, HTML5, CSS3 y JavaScript Vanilla que integra dos agentes inteligentes especializados en **Microsoft Foundry**: **GootWork People** (Recursos Humanos) y **GootWork Support** (Soporte Técnico y Atención al Cliente).

## 2. Objetivo general y objetivos específicos

### Objetivo general
Desarrollar e integrar una aplicación web empresarial conectada a dos agentes especializados en Microsoft Foundry, con memoria conversacional persistente, consulta dinámica de incidencias en SQLite3 mediante Function Calling y controles de alcance temático y documental.

### Objetivos específicos
1. Configurar un entorno Python aislado con autenticación segura mediante **Azure Identity** (`DeviceCodeCredential` / `InteractiveBrowserCredential`) compatible con equipos institucionales sin permisos de administrador.
2. Integrar los agentes `GootWorkPeople` y `GootWorkSupport` mediante `agent_reference` y una lista cerrada de identificadores.
3. Implementar el **Reto 01** (memoria conversacional persistente y aislada por sesión y agente en `data/gootwork_chat.db`).
4. Implementar el **Reto 02** (base de datos `data/gootwork_support.db` con 20 incidencias `TK-001` a `TK-020` y herramientas de solo lectura vía Function Calling exclusivamente para `GootWorkSupport`).
5. Aplicar defensa en profundidad contra consultas de cultura general, búsquedas en Internet, manipulación de instrucciones y escritura no autorizada en base de datos.

## 3. Ficha de análisis empresarial de GootWork People

Resumen operativo (detalle completo en [docs/analisis_empresarial.md](analisis_empresarial.md)):
- **Identificador técnico:** `GootWorkPeople` · **Área:** Recursos Humanos · **Color de interfaz:** `#718B79`.
- **Base documental:** `GootWork_Manual_Recursos_Humanos.pdf` (vía File Search).
- **Funciones:** Vacaciones, permisos y licencias, horarios, asistencia, beneficios documentados, incorporación laboral, capacitación, SST y procedimientos administrativos.
- **Restricciones:** No aprueba solicitudes, no inventa salarios ni saldos, no usa Internet ni conocimiento general, deriva temas técnicos a `GootWork Support`.

## 4. Ficha de análisis empresarial de GootWork Support

Resumen operativo (detalle completo en [docs/analisis_empresarial.md](analisis_empresarial.md)):
- **Identificador técnico:** `GootWorkSupport` · **Área:** Soporte Técnico y Atención al Cliente · **Color de interfaz:** `#587487`.
- **Fuentes autorizadas:** `GootWork_Manual_Soporte_Tecnico.pdf` (File Search) y herramientas de solo lectura sobre `data/gootwork_support.db`.
- **Funciones:** Servicios tecnológicos, diagnóstico básico, recuperación de cuentas, conectividad, software/hardware, registro y clasificación de incidencias (P1–P4), escalamiento y consulta dinámica de tickets.
- **Restricciones:** Solo lectura en SQLite3, no solicita contraseñas ni tokens, no inventa estados de tickets, deriva temas laborales a `GootWork People`.

## 5. Configuración de Microsoft Foundry

- **Endpoint del proyecto:** `https://proyecto-agente01.services.ai.azure.com/api/projects/proyecto_agente01`
- **Endpoint Azure OpenAI:** `https://proyecto-agente01.openai.azure.com/openai/v1`
- **Tenant ID:** `b4a40545-7779-4b38-aff7-1f1738f80840`
- **Agentes configurados:** `GootWorkPeople` y `GootWorkSupport` (existentes en el proyecto; no se crearon agentes adicionales).
- **Instrucciones definitivas documentadas localmente:** [docs/instrucciones/GootWorkPeople.txt](instrucciones/GootWorkPeople.txt) y [docs/instrucciones/GootWorkSupport.txt](instrucciones/GootWorkSupport.txt).
- **Estado de verificación remota:** La auditoría de lectura (`client.agents.get`) devolvió error RBAC `Microsoft.CognitiveServices/accounts/AIServices/agents/read` para la identidad `4dd889ca-630c-46b3-b483-d2cc75b7827a`. Requiere asignación de rol **Azure AI User** en el recurso `proyecto-agente01` para completar la auditoría y las pruebas en vivo.

## 6. Arquitectura de la solución

La arquitectura implementada sigue un patrón cliente-servidor en capas donde Flask orquesta el navegador, SQLite3 y Microsoft Foundry (diagramas Mermaid completos en [docs/arquitectura.md](arquitectura.md)):
- **Frontend:** `static/index.html`, `static/css/style.css`, `static/js/app.js` (100 % local, sin CDN).
- **Backend:** `app.py`, `config.py` y servicios modulares en `services/` (`auth_service.py`, `foundry_service.py`, `conversation_service.py`, `scope_service.py`, `ticket_service.py`).
- **Persistencia local:** `data/gootwork_chat.db` y `data/gootwork_support.db`.

## 7. Configuración del entorno Python

- **Versión de Python verificada:** `Python 3.13.5` en entorno virtual `.venv`.
- **Dependencias instaladas en `requirements.txt`:**
  - `flask==3.1.3`
  - `python-dotenv==1.2.4`
  - `azure-ai-projects==2.11.0`
  - `azure-identity==1.27.1`
  - `openai==3.63.0`

## 8. Autenticación mediante Azure Identity

Implementada en `services/auth_service.py`:
- Método principal validado: **`DeviceCodeCredential`** (`AZURE_AUTH_MODE=device_code`), que completó exitosamente el inicio de sesión institucional sin permisos de administrador ni Azure CLI.
- Método alternativo configurable: **`InteractiveBrowserCredential`** (`AZURE_AUTH_MODE=interactive_browser`).
- La credencial se reutiliza en memoria durante la vida del proceso Flask; no se almacenan tokens en SQLite ni en el repositorio.

## 9. Desarrollo del backend Flask

Implementado en `app.py` con cookies de sesión `HttpOnly` y `SameSite=Lax`:
- `GET /`: Sirve la interfaz web.
- `GET /api/health`: Reporta el estado real del backend, bases SQLite y configuración de Foundry.
- `GET /api/agents`: Devuelve la lista cerrada de agentes (`people`, `support`).
- `GET/PATCH/DELETE /api/conversations`: Gestión del historial aislado por sesión y agente.
- `POST /api/chat`: Orquesta validación, persistencia, defensa de alcance temático, invocación a Foundry y validación de respaldo.

## 10. Desarrollo de la interfaz web

Implementada en `static/` con paleta mate y desaturada (`#292E32`, `#F4F3EF`, `#FFFFFF`, `#DEDFDA`, `#718B79` para People, `#587487` para Support, `#A65D5D` para errores), tipografía `Segoe UI`, barra lateral fija en escritorio, renderizador Markdown seguro local (sin dependencias CDN), copia de respuestas, recuperación de texto ante errores, botón de reintento y apartado discreto **Fuentes consultadas**.

> *[ESPACIO RESERVADO PARA CAPTURA: Interfaz principal de GootWork People y GootWork Support — `docs/evidencias/01_interfaz_gootwork_people.png` y `02_interfaz_gootwork_support.png`]*

## 11. Integración de ambos agentes

Implementada en `services/foundry_service.py`:
- Lista cerrada: `people → GootWorkPeople`, `support → GootWorkSupport`.
- Invocación mediante `openai_client.responses.create` con `extra_body={"agent_reference": {"name": agent_name, "type": "agent_reference"}}`.
- Extracción objetiva de metadatos de respuesta (`file_search_call`, `file_citations`, `web_search_call`, `tools_executed`).

## 12. Pruebas de GootWork People

- **Pruebas locales automatizadas (alcance, derivación, persistencia):** Aprobadas (`tests/test_scope.py`, `tests/test_conversations.py`, `tests/test_app.py`).
- **Pruebas documentales en vivo contra Microsoft Foundry (5 preguntas de la ficha empresarial):** *Pendientes de ejecución tras asignación de permisos RBAC en `proyecto-agente01`.*

> *[ESPACIO RESERVADO PARA CAPTURA: Respuesta documental de GootWork People con Fuentes consultadas]*

## 13. Pruebas de GootWork Support

- **Pruebas locales automatizadas (herramientas SQLite, solo lectura, autorización, alcance):** Aprobadas (`tests/test_tickets.py`, `tests/test_scope.py`).
- **Pruebas documentales en vivo contra Microsoft Foundry (5 preguntas técnicas):** *Pendientes de ejecución tras asignación de permisos RBAC en `proyecto-agente01`.*

> *[ESPACIO RESERVADO PARA CAPTURA: Respuesta documental y consulta de ticket de GootWork Support]*

## 14. Restricciones temáticas y documentales

Se implementó defensa en profundidad en `services/scope_service.py`:
- **Capa 1:** Instrucciones restrictivas definitivas en `docs/instrucciones/`.
- **Capa 2:** Clasificación contextual en Flask (bloquea cultura general, prompt injection, solicitudes de búsqueda web, intentos de escritura en BD y deriva consultas cruzadas).
- **Capa 3:** Invocación a Foundry con File Search / Function Calling autorizado.
- **Capa 4:** Validación de respaldo y bloqueo automático si se detecta `web_search_invoked`.

Las pruebas automatizadas en `tests/test_scope.py` (7/7 aprobadas) verificaron el bloqueo de las 16 consultas de restricción y derivación cruzada. No se declara seguridad absoluta; las pruebas multi-turno en vivo contra Foundry quedan pendientes de la habilitación RBAC.

## 15. Reto 01: memoria conversacional

Implementado en `services/conversation_service.py` sobre `data/gootwork_chat.db`:
- Tablas `conversations` y `messages` con aislamiento por `session_id` y `agent_key`.
- Creación diferida al primer mensaje válido, renombrado y eliminación con confirmación.
- Almacenamiento de `last_response_id` para encadenar turnos con `previous_response_id`.
- Verificado mediante `tests/test_conversations.py` y `tests/test_app.py`.

> *[ESPACIO RESERVADO PARA CAPTURA: Continuidad multi-turno y persistencia tras recarga]*

## 16. Reto 02: fuente de datos dinámica

Implementado en `scripts/init_db.py` y `services/ticket_service.py` sobre `data/gootwork_support.db`:
- 20 incidencias ficticias (`TK-001` a `TK-020`) con estados y prioridades validados (`P1`–`P4`).
- Herramientas de solo lectura (`get_ticket`, `list_tickets`, `get_ticket_statistics`) abiertas con URI `?mode=ro`, consultas SQL parametrizadas y control de propietario (`owner_email`).
- Ciclo real de Function Calling integrado exclusivamente para `GootWorkSupport` en `services/foundry_service.py`.
- Verificado mediante `tests/test_tickets.py` (10/10 pruebas aprobadas).

## 17. Prueba de actualización de tickets

Implementada en `scripts/update_ticket.py` y validada en `test_dynamic_update_reflected_immediately`:
- `TK-001` inicia en estado `Pendiente`.
- Al ejecutar `.\.venv\Scripts\python.exe scripts/update_ticket.py --code TK-001 --status "En proceso"`, la lectura inmediata mediante `get_ticket("TK-001")` refleja `En proceso` sin modificar PDFs ni instrucciones.

> *[ESPACIO RESERVADO PARA CAPTURA: Antes y después de actualizar TK-001 en la interfaz web]*

## 18. Integración conjunta

El conjunto de 23 pruebas automatizadas locales (`tests.test_tickets`, `tests.test_conversations`, `tests.test_scope`, `tests.test_app`) se ejecutó con `.venv\Scripts\python.exe -m unittest` obteniendo **23 aprobadas, 0 fallidas**.

## 19. Resultados y limitaciones

- **Resultados alcanzados:** Arquitectura completa funcional en local (Flask, interfaz empresarial, Reto 01 en SQLite3, Reto 02 en SQLite3 con Function Calling de solo lectura, defensa en profundidad y autenticación `DeviceCodeCredential` validada).
- **Limitación actual:** La identidad autenticada en Azure (`4dd889ca-630c-46b3-b483-d2cc75b7827a`) carece del permiso RBAC `Microsoft.CognitiveServices/accounts/AIServices/agents/read` en `proyecto-agente01`, lo que bloquea la auditoría remota y requiere asignación de rol **Azure AI User** antes de ejecutar las pruebas en vivo y capturar evidencias finales.
- **Limitación de laboratorio:** La autorización por propietario de tickets utiliza una identidad ficticia local (`DEFAULT_LAB_USER`) con fines académicos y no sustituye un sistema corporativo de autenticación empresarial.

## 20. Conclusiones

1. Se construyó una aplicación empresarial modular, limpia y verificable con Python, Flask y SQLite3 que separa estrictamente los ámbitos de Recursos Humanos y Soporte Técnico.
2. El uso de SQLite3 en modo solo lectura (`?mode=ro`), consultas parametrizadas y listas permitidas garantiza el dinamismo del Reto 02 sin exponer la base de datos a escrituras ni inyecciones SQL.
3. La defensa en profundidad (instrucciones + validación contextual en Flask + verificación de metadatos) reduce significativamente el riesgo de respuestas fuera de ámbito o manipulación de instrucciones, manteniendo transparencia sobre las limitaciones residuales.
