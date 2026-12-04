# Arquitectura del Sistema — GootWork AI Hub

> **Estado:** Diseño arquitectónico de la Fase 01. Ningún componente de código ni base de datos ha sido implementado todavía.

---

## 1. Visión general de la arquitectura

**GootWork AI Hub** sigue una arquitectura web cliente-servidor en capas, donde el **backend Flask** actúa como único orquestador entre la interfaz web, la base de datos local **SQLite** y los agentes existentes en **Microsoft Foundry**. El navegador nunca se comunica directamente con Azure ni posee credenciales.

### Diagrama de arquitectura general

```mermaid
flowchart TB
    subgraph Cliente["Frontend (Navegador Web)"]
        UI["HTML5 / CSS3 / JS\n- Barra lateral fija\n- Selector manual de agente\n- Historial y Nueva conversación\n- Tema claro/oscuro\n- Renderizado Markdown seguro"]
    end

    subgraph Backend["Backend Python / Flask (Orquestador)"]
        API["Controladores HTTP / REST\n(Validación de sesión, agente y entrada)"]
        GUARD["Capa de Guardrails y Alcance Temático\n(Contextual, no solo palabras prohibidas)"]
        CONV["Gestor de Conversaciones y Contexto\n(Aislamiento por sesión/usuario y agente)"]
        FOUNDRY_CLIENT["Cliente Microsoft Foundry\n(Referencia explícita al agente + Auth Azure Identity)"]
        TOOLS["Motor de Function Calling\n(Solo lectura: get_ticket, list_tickets, get_ticket_statistics)"]
    end

    subgraph Persistencia["Almacenamiento Local (SQLite)"]
        DB_CONV[("Tablas de Conversaciones\ny Mensajes")]
        DB_TKT[("Tabla de Incidencias\n(Mínimo 20 tickets ficticios)")]
    end

    subgraph Azure["Microsoft Foundry (Nube)"]
        AUTH["Azure Identity\n(InteractiveBrowserCredential /\nDeviceCodeCredential)"]
        AG_PEOPLE["Agente: GootWorkPeople\n+ Documentación RR. HH."]
        AG_SUPPORT["Agente: GootWorkSupport\n+ Documentación Soporte"]
    end

    UI <-->|"HTTP / JSON (Cookie de sesión HttpOnly)"| API
    API --> GUARD
    API --> CONV
    CONV <--> DB_CONV
    GUARD --> FOUNDRY_CLIENT
    FOUNDRY_CLIENT --> AUTH
    FOUNDRY_CLIENT <-->|"Invocación explícita por agente"| AG_PEOPLE
    FOUNDRY_CLIENT <-->|"Invocación explícita por agente + Tools"| AG_SUPPORT
    FOUNDRY_CLIENT <--> TOOLS
    TOOLS -->|"SQL parametrizado (SELECT)"| DB_TKT
```

---

## 2. Arquitectura de contexto conversacional (Reto 01)

El diseño del contexto conversacional resuelve el aislamiento entre agentes, conversaciones y usuarios en equipos compartidos, y aborda explícitamente el riesgo de pérdida de instrucciones al encadenar turnos.

### Principios de diseño

1. **Aislamiento estricto:** Cada conversación pertenece a un único `session_owner_id` (identificador de sesión firmado en cookie `HttpOnly` de Flask, sin exponer historial de otros usuarios en el mismo equipo) y a un único `agent_key` (`people` o `support`). Nunca se mezclan mensajes de `GootWorkPeople` con `GootWorkSupport`.
2. **Creación controlada de conversaciones:** Solo se crea una nueva conversación cuando el usuario pulsa **Nueva conversación** o envía el primer mensaje sin conversación activa. Los mensajes posteriores reutilizan el `conversation_id` activo, evitando crear una conversación por cada mensaje.
3. **Evaluación de `previous_response_id` y persistencia de instrucciones:**
   - En la Fase de integración con Microsoft Foundry se evaluará la compatibilidad real de `previous_response_id` (o el mecanismo equivalente del SDK oficial de Foundry para agentes) verificando si mantiene la referencia al agente y sus instrucciones del sistema.
   - **Regla defensiva:** Nunca asumir que las instrucciones del agente se preservan automáticamente en continuaciones. En cada turno se invocará explícitamente al agente configurado y, si el mecanismo de continuación debilita el alcance, se reforzará la referencia/instrucciones de alcance en la solicitud o se reconstruirá el contexto controlado desde SQLite.
4. **Protección contra respuestas tardías (race conditions) en frontend:** Cada solicitud lleva un `request_id` y `conversation_id`. Si el usuario cambia de conversación o de agente antes de que llegue la respuesta, el frontend descarta la renderización sobre la vista actual (la respuesta igual queda persistida en su conversación original en SQLite) y actualiza el indicador de procesamiento únicamente para solicitudes activas de la vista actual.

### Diagrama de flujo de contexto conversacional

```mermaid
sequenceDiagram
    actor U as Usuario
    participant FE as Frontend (JS)
    participant API as Backend Flask
    participant DB as SQLite (Historial)
    participant MF as Microsoft Foundry (Agente)

    U->>FE: Selecciona agente y envía mensaje
    FE->>FE: Activa indicador de carga (vinculado a request_id y conversation_id)
    FE->>API: POST /api/chat {agent, conversation_id, message, request_id}
    API->>API: Valida cookie de sesión (session_owner_id) y pertenencia de conversation_id
    API->>DB: Verifica/crea conversación (solo si no existe) y guarda mensaje del usuario
    API->>API: Aplica capa de alcance temático contextual
    API->>MF: Invoca agente explícito (GootWorkPeople o GootWorkSupport) + contexto/previous_response_id
    MF-->>API: Respuesta del agente + nuevo response_id
    API->>DB: Guarda respuesta, actualiza response_id y timestamp
    API-->>FE: 200 OK {conversation_id, request_id, response_markdown}
    FE->>FE: Verifica si conversation_id y request_id siguen activos
    alt Conversación sigue activa
        FE->>FE: Renderiza Markdown seguro y desactiva indicador de carga
    else Usuario cambió de chat
        FE->>FE: No sobreescribe la vista actual (queda guardado en historial)
    end
```

---

## 3. Arquitectura de consulta dinámica con Function Calling (Reto 02)

Solo **GootWork Support** tendrá acceso a herramientas de consulta sobre la tabla de incidencias en SQLite. **GootWork People** no recibirá declaraciones de herramientas de tickets.

### Herramientas autorizadas (estrictamente de solo lectura)

| Herramienta | Propósito | Parámetros previstos | Validaciones |
| :--- | :--- | :--- | :--- |
| `get_ticket` | Consultar detalle completo de un ticket específico. | `ticket_id` (ej. `INC-1001`) | Formato estricto por expresión regular; consulta `SELECT` parametrizada. |
| `list_tickets` | Listar tickets filtrados por estado, prioridad, categoría o límite. | `status` (opcional), `priority` (opcional), `category` (opcional), `limit` (opcional, máx. acotado) | Lista blanca (`allowlist`) de estados/prioridades válidos; `limit` entero acotado; `SELECT` parametrizado. |
| `get_ticket_statistics` | Obtener conteos agregados por estado, prioridad y categoría. | Sin parámetros obligatorios (o filtro de estado validado) | `SELECT COUNT(...) GROUP BY ...` sin entrada SQL dinámica. |

### Garantía de dinamismo

Las herramientas ejecutan consultas directas contra SQLite en cada invocación (sin caché persistente que oculte cambios). Por lo tanto, cualquier modificación autorizada realizada directamente en SQLite (por ejemplo, cambiar el estado o prioridad de un ticket) se reflejará inmediatamente en las respuestas posteriores de **GootWork Support** sin modificar PDFs ni instrucciones del agente.

### Diagrama de Function Calling dinámico

```mermaid
sequenceDiagram
    actor U as Usuario
    participant API as Backend Flask
    participant MF as Microsoft Foundry (GootWorkSupport)
    participant TOOLS as Validador y Herramientas SQLite
    participant DB as SQLite (Tabla tickets)

    U->>API: "¿Cuál es el estado del ticket INC-1001?"
    API->>MF: Envía consulta al agente GootWorkSupport (con esquema de herramientas read-only)
    MF-->>API: Solicitud de herramienta: get_ticket(ticket_id="INC-1001")
    API->>TOOLS: Valida nombre de herramienta (allowlist) y parámetros
    TOOLS->>DB: SELECT * FROM tickets WHERE ticket_id = ? ("INC-1001")
    DB-->>TOOLS: Registro actualizado del ticket (o vacío)
    TOOLS-->>API: Resultado estructurado JSON (solo lectura)
    API->>MF: Devuelve tool_output manteniendo referencia e identidad de GootWorkSupport
    MF-->>API: Respuesta final en Markdown basada en el dato real
    API-->>U: Presenta respuesta con estado actualizado del ticket
```

---

## 4. Prevención de errores de la implementación anterior y defensa en profundidad

Para evitar las fallas observadas en implementaciones previas, se planifica una estrategia de **defensa en profundidad** (reconociendo explícitamente que **no existe seguridad absoluta**, pero reduciendo drásticamente la superficie de falla):

| Riesgo / Error previo | Mecanismo de prevención planificado |
| :--- | :--- |
| **Pérdida de identidad** | Cada llamada a Foundry referencia explícitamente al agente seleccionado (`GootWorkPeople` o `GootWorkSupport`). Nunca se invoca el modelo base sin agente. |
| **Respuestas de cultura general fuera del ámbito** | Capa de alcance temático contextual en backend + instrucciones del agente. Evalúa intención y continuidad de la conversación (por ejemplo, si el usuario responde "sí, explícame más" a una respuesta previa válida de RR. HH., se permite; si desvía a temas ajenos, se rechaza o deriva). No depende únicamente de listas estáticas de palabras prohibidas. |
| **Manipulación de instrucciones (Prompt Injection)** | Validación de entradas sospechosas que intenten redefinir rol o revelar instrucciones del sistema + refuerzo de alcance del agente en backend + pruebas adversariales en el plan de pruebas. |
| **Pérdida de instrucciones durante `previous_response_id`** | Pruebas dedicadas de verificación en Fase 03. Si `previous_response_id` degrada las restricciones en turnos largos, se aplicará refuerzo explícito de contexto/agente o gestión controlada del historial desde SQLite. |
| **Pérdida de instrucciones durante Function Calling** | Al retornar `tool_output`, el backend mantiene la referencia al agente `GootWorkSupport`, sanitiza/estructura la salida de la herramienta y valida que solo se ejecuten funciones de la lista blanca de solo lectura. |
| **Invocación accidental del modelo sin agente** | Encapsulación en un único servicio `foundry_client` que exige un `agent_key` válido (`people` \| `support`) y rechaza llamadas sin identificador de agente configurado. |
| **Mezcla de contextos** | Validación en backend de que `conversation.agent_key == request.agent_key` y `conversation.session_owner_id == current_session_id`. |
| **Creación accidental de conversaciones por cada mensaje** | El frontend envía el `conversation_id` activo y el backend solo crea un registro nuevo cuando `conversation_id` es nulo. |
| **Indicadores de procesamiento fantasma** | Estado de carga en frontend controlado en bloque `try/finally` y asociado a `request_id` activos; si no hay peticiones en curso para la vista actual, el indicador permanece oculto. |
| **Respuestas tardías en conversaciones incorrectas** | Verificación de `activeConversationId === response.conversation_id` antes de pintar en el DOM. |
| **Exposición de credenciales** | Uso de `.env` excluido en `.gitignore`, sin secretos en código ni frontend, y autenticación mediante Azure Identity sin persistir tokens en el repositorio. |

---

## 5. Autenticación en equipos institucionales

Dado que el proyecto debe ejecutarse en una computadora institucional **sin permisos de administrador** y **sin depender obligatoriamente de Azure CLI**:

- Se utilizará la librería oficial **`azure-identity`** en Python.
- **Modo principal:** `InteractiveBrowserCredential` (abre el navegador del usuario para iniciar sesión con su cuenta autorizada de Microsoft/Azure sin requerir privilegios de administrador).
- **Modo alternativo (fallback configurable por `.env`):** `DeviceCodeCredential` (muestra un código y URL en consola para autenticar desde cualquier navegador si el entorno restringe puertos locales de redirección).
- Ningún token ni credencial se almacenará dentro del repositorio del proyecto.

---

## 6. Diseño de interfaz previsto

- **Layout:** Barra lateral fija en escritorio (sin botones innecesarios de cierre o retracción) y adaptación responsive para pantallas pequeñas.
- **Barra lateral:** Selector manual de agentes (`GootWork People` / `GootWork Support`), botón **Nueva conversación**, historial de conversaciones del agente seleccionado con opciones de renombrar y eliminar, y conmutador de tema claro/oscuro.
- **Identidad visual por agente:** Acentos dinámicos según el agente activo (`#0D9488` para GootWork People, `#2563EB` para GootWork Support), mostrando nombre, área y eslogan.
- **Área de chat:** Preguntas sugeridas al iniciar una conversación vacía, renderizado **Markdown seguro** (sanitizado contra XSS, con soporte para títulos, negritas, listas y tablas), botón para copiar cada respuesta e indicador real de procesamiento.
