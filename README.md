# GootWork AI Hub

Aplicación web empresarial (simulación académica para **SENATI** — Curso **AI-900T00**, Semana 14, Actividad **HT09**) desarrollada por **Adriel Vergaray Galvez** para la empresa simulada **GootWork S.A.C.**

## Agentes integrados

| Agente | Nombre técnico | Área | Color | Fuentes autorizadas |
| :--- | :--- | :--- | :--- | :--- |
| **GootWork People** | `GootWorkPeople` | Recursos Humanos | `#718B79` | `GootWork_Manual_Recursos_Humanos.pdf` (File Search) |
| **GootWork Support** | `GootWorkSupport` | Soporte Técnico y Atención al Cliente | `#587487` | `GootWork_Manual_Soporte_Tecnico.pdf` (File Search) + SQLite3 solo lectura (`data/gootwork_support.db`) |

## Ejecución local

```powershell
# 1. Inicializar bases de datos SQLite3 (si aún no existen)
.\.venv\Scripts\python.exe scripts/init_db.py

# 2. Iniciar la aplicación Flask (sin modo debug)
.\.venv\Scripts\python.exe app.py
```

Abrir en el navegador: **http://127.0.0.1:5000**

## Comandos de pruebas y administración

```powershell
# Pruebas automatizadas locales (23 pruebas: tickets, conversaciones, alcance, Flask)
.\.venv\Scripts\python.exe -m unittest tests.test_tickets tests.test_conversations tests.test_scope tests.test_app -v

# Actualización administrativa de ticket para demostración del Reto 02
.\.venv\Scripts\python.exe scripts/update_ticket.py --code TK-001 --status "En proceso"

# Auditoría en vivo de agentes en Microsoft Foundry (requiere rol Azure AI User en proyecto-agente01)
.\.venv\Scripts\python.exe -m tests.test_connection
```

## Documentación académica y técnica

- [Informe de laboratorio (HT09)](docs/informe_laboratorio.md)
- [Guía de demostración y sustentación](docs/guia_demostracion.md)
- [Análisis empresarial](docs/analisis_empresarial.md)
- [Arquitectura del sistema](docs/arquitectura.md)
- [Plan de desarrollo](docs/plan_desarrollo.md)
- [Plan de pruebas](docs/plan_pruebas.md)
- [Instrucciones definitivas de agentes](docs/instrucciones/)
- [Guía de evidencias](docs/evidencias/README.md)
