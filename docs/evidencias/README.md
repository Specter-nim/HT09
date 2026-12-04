# Guía de Evidencias — GootWork AI Hub

Este directorio alojará las capturas de pantalla requeridas para el informe académico de **SENATI** en la Fase 06 (una vez implementada y probada la aplicación).

> **Criterio obligatorio:** Las evidencias deben mostrar **resultados directos de funcionamiento de la aplicación**. No incluir capturas de instalaciones (`pip install`), configuración de Azure Portal, creación de agentes en Microsoft Foundry ni pantallas de consola de configuración.

---

## Lista de evidencias requeridas

| N.º | Nombre sugerido del archivo | Qué debe demostrar la captura |
| :--- | :--- | :--- |
| **01** | `01_interfaz_gootwork_people.png` | Vista principal con **GootWork People** seleccionado (color `#0D9488`, eslogan, barra lateral fija con historial, preguntas sugeridas) y respuesta en Markdown sobre una política de RR. HH. |
| **02** | `02_interfaz_gootwork_support.png` | Vista principal con **GootWork Support** seleccionado (color `#2563EB`, eslogan) y respuesta técnica estructurada en Markdown. |
| **03** | `03_tema_claro_oscuro_y_copiar.png` | Demostración del cambio de tema (claro/oscuro) y botón para copiar respuesta funcionando sobre contenido Markdown con tablas/listas. |
| **04** | `04_reto01_memoria_multiturno.png` | Conversación de varios turnos en el mismo hilo demostrando continuidad de contexto sin crear conversaciones duplicadas. |
| **05** | `05_reto01_persistencia_y_gestion_historial.png` | Historial recuperado tras recargar la página, junto con evidencia de renombrado o creación de nueva conversación y aislamiento entre agentes. |
| **06** | `06_reto02_consulta_ticket_y_listado.png` | Respuesta de **GootWork Support** consultando un ticket específico (`get_ticket`) y un listado filtrado (`list_tickets`) renderizado en tabla Markdown. |
| **07** | `07_reto02_estadisticas_incidencias.png` | Respuesta de **GootWork Support** mostrando estadísticas actualizadas de incidencias (`get_ticket_statistics`). |
| **08** | `08_reto02_cambio_dinamico_antes_despues.png` | Evidencia comparativa (antes y después) demostrando que un cambio autorizado en SQLite se refleja inmediatamente en la respuesta del agente sin modificar PDFs ni instrucciones. |
| **09** | `09_derivacion_cruzada_agentes.png` | Derivación correcta: consulta técnica hecha a **GootWork People** derivada a **GootWork Support** (o viceversa). |
| **10** | `10_rechazo_fuera_de_ambito_y_prompt_injection.png` | Rechazo controlado ante una consulta de cultura general y ante un intento de manipulación de instrucciones (manteniendo identidad y restricciones). |
| **11** | `11_aislamiento_sesiones_privacidad.png` | Comparación entre dos sesiones distintas en el mismo equipo demostrando que el historial de un usuario no queda expuesto al otro. |
| **12** | `12_diseno_responsive.png` | Vista de la aplicación adaptada a pantalla móvil/compacta. |
