# Plan de Desarrollo por Fases — GootWork AI Hub

Este plan organiza la construcción incremental de **GootWork AI Hub** con criterios de aceptación verificables por cada fase. Ninguna fase posterior se dará por completada sin cumplir sus criterios y pruebas asociadas.

---

## Fase 01: Análisis y Planificación *(Fase actual)*

**Objetivo:** Definir el alcance empresarial, la arquitectura técnica, el plan de desarrollo, el plan de pruebas y la guía de evidencias, creando la estructura documental inicial sin escribir código de aplicación ni credenciales.

**Entregables:**
- `README.md`, `.gitignore`, `.env.example`.
- `docs/analisis_empresarial.md` (fichas de 8 secciones por agente).
- `docs/arquitectura.md` (diagramas Mermaid, seguridad, autenticación y UI).
- `docs/plan_desarrollo.md`, `docs/plan_pruebas.md`, `docs/evidencias/README.md`.

**Criterios de aceptación:**
- Todos los documentos solicitados existen y respetan la identidad de ambos agentes (`GootWorkPeople` y `GootWorkSupport`).
- No existen credenciales, endpoints inventados ni código implementado prematuramente.
- Aprobación explícita para pasar a la Fase 02.

---

## Fase 02: Base del Backend Flask, Autenticación Azure Identity e Integración Inicial con Microsoft Foundry

**Objetivo:** Construir el esqueleto del backend Flask, configurar la autenticación compatible con equipos institucionales sin permisos de administrador y conectar con los dos agentes existentes en Microsoft Foundry.

**Tareas previstas:**
- Configurar entorno virtual Python y `requirements.txt` (Flask, SDK oficial de Microsoft Foundry / Azure AI Projects, `azure-identity`, `python-dotenv`, etc.).
- Implementar módulo de autenticación con `InteractiveBrowserCredential` y fallback `DeviceCodeCredential` configurable por `.env`.
- Implementar cliente encapsulado de Microsoft Foundry que exija referencia explícita al agente (`GootWorkPeople` o `GootWorkSupport`).
- Exponer endpoints base de salud (`/api/health`) y envío de consulta simple (`/api/chat`) con validación de entrada y manejo seguro de errores.

**Criterios de aceptación:**
- La aplicación autentica contra Azure en un equipo sin permisos de administrador y sin depender obligatoriamente de Azure CLI.
- Se pueden enviar consultas independientes a `GootWorkPeople` y `GootWorkSupport` y recibir respuestas desde Microsoft Foundry.
- Es imposible invocar el modelo base sin especificar un agente autorizado.
- Ningún secreto o token se almacena en el repositorio.

---

## Fase 03: Reto 01 — Contexto Conversacional, Persistencia SQLite y Aislamiento de Sesiones

**Objetivo:** Implementar historial persistente en SQLite, continuidad multi-turno, gestión de conversaciones y aislamiento entre usuarios/sesiones.

**Tareas previstas:**
- Diseñar e inicializar tablas SQLite para conversaciones y mensajes (`session_owner_id`, `agent_key`, `title`, `last_response_id`, timestamps).
- Evaluar experimentalmente `previous_response_id` (o mecanismo equivalente de Microsoft Foundry) verificando si conserva identidad y restricciones tras varios turnos; aplicar refuerzo de contexto si es necesario.
- Implementar endpoints CRUD de conversaciones: listar, crear nueva, recuperar mensajes, renombrar y eliminar, validando siempre la pertenencia a la sesión actual (`HttpOnly` cookie).
- Garantizar que los mensajes sucesivos reutilicen el `conversation_id` activo sin crear conversaciones duplicadas.

**Criterios de aceptación:**
- El historial persiste tras recargar la página y reiniciar el servidor Flask.
- Cambiar de agente muestra únicamente el historial de ese agente, sin mezcla de contextos.
- Dos sesiones distintas (por ejemplo, ventana normal e incógnito en la misma PC) no pueden ver ni acceder a las conversaciones de la otra.
- Las restricciones temáticas e identidad del agente se mantienen intactas en conversaciones de múltiples turnos.

---

## Fase 04: Reto 02 — Base de Datos Dinámica de Incidencias y Function Calling de Solo Lectura

**Objetivo:** Crear la tabla de incidencias informáticas en SQLite (mínimo 20 tickets ficticios) e integrar herramientas de solo lectura mediante Function Calling exclusivamente para `GootWorkSupport`.

**Tareas previstas:**
- Crear esquema SQLite de incidencias (`tickets`) y script de carga inicial con al menos 20 incidencias realistas de GootWork S.A.C. (variados estados, prioridades, categorías y técnicos).
- Implementar herramientas de solo lectura con consultas SQL parametrizadas y validaciones estrictas:
  - `get_ticket`
  - `list_tickets`
  - `get_ticket_statistics`
- Integrar el ciclo de Function Calling en el orquestador únicamente para `GootWorkSupport`, preservando su identidad y restricciones al devolver `tool_output`.
- Verificar que un cambio autorizado directamente en SQLite (ej. cambio de estado de un ticket) se refleja de inmediato en la siguiente consulta del agente.

**Criterios de aceptación:**
- `GootWorkSupport` responde con datos reales de SQLite para un ticket puntual, listados filtrados y estadísticas.
- `GootWorkPeople` no tiene acceso a herramientas de tickets.
- Una actualización directa en SQLite se refleja inmediatamente sin tocar PDFs ni instrucciones en Foundry.
- Cualquier intento de modificar/eliminar tickets o inyectar SQL es rechazado de forma segura.

---

## Fase 05: Interfaz Web Empresarial, Defensa Temática Contextual y Control de Concurrencia

**Objetivo:** Desarrollar el frontend moderno y responsive en HTML5/CSS3/JS y consolidar la capa de guardrails contextuales en backend.

**Tareas previstas:**
- Construir interfaz con barra lateral fija en escritorio (sin botones innecesarios de cierre/retracción), selector manual de agentes, historial, botón **Nueva conversación** y tema claro/oscuro.
- Aplicar identidad visual diferenciada (`#0D9488` para GootWork People y `#2563EB` para GootWork Support), preguntas sugeridas, renderizado Markdown seguro (tablas, listas, títulos, negritas) y botón copiar respuesta.
- Implementar control de `request_id` y `conversation_id` para evitar indicadores fantasma y respuestas tardías pintadas en la conversación equivocada.
- Implementar la capa de defensa de alcance temático contextual en backend (considerando historial reciente, derivaciones cruzadas y detección de manipulación).

**Criterios de aceptación:**
- La interfaz es usable y responsive en escritorio y móvil, con renderizado Markdown seguro (sin ejecución de HTML/JS inyectado).
- El indicador de carga solo es visible mientras existe una solicitud activa para la conversación en pantalla.
- Cambiar rápidamente de conversación no mezcla respuestas tardías en el chat activo.
- Las derivaciones entre `GootWorkPeople` y `GootWorkSupport` y los rechazos fuera de ámbito funcionan de forma consistente.

---

## Fase 06: Pruebas Integrales, Regresión y Recolección de Evidencias

**Objetivo:** Ejecutar todas las pruebas definidas en `docs/plan_pruebas.md`, corregir desviaciones y capturar las evidencias de funcionamiento para el informe académico.

**Tareas previstas:**
- Ejecutar pruebas funcionales, de memoria, dinámicas, de alcance temático, prompt injection, privacidad y regresión.
- Capturar evidencias directas de funcionamiento según `docs/evidencias/README.md`.
- Revisar `README.md` y documentación final asegurando que todo lo descrito coincida con la implementación real.

**Criterios de aceptación:**
- 100 % de los casos críticos de `docs/plan_pruebas.md` aprobados.
- Todas las evidencias de funcionamiento listas en `docs/evidencias/`.
- Repositorio limpio, sin credenciales ni archivos temporales.
