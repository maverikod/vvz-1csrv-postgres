"""Parameter schemas of the contour: the 14 parameter columns of the matrix.

A command declares the subset of columns it accepts; the constraints of a column are
identical for every command that accepts it (matrix, parameter table). The values are
the snapshot of the matrix TODO 3c71a756-8fbc-4f6c-9885-eb2ab152897d.

Two constraints of the table are state checks of the product and are deliberately absent
from the schemas: `db_name` is not a template database and `transfer_id` names a completed
upload session. The adapter does not validate the JSON Schema `format` keyword, so the
uuid4 columns carry the strict pattern that refuses a malformed identifier with a value
violation. The transfer session identifier is the one of the adapter 9.1.2: `tr_` and 32
hexadecimal characters, never a uuid4.
"""

from __future__ import annotations

from typing import Any, Dict

#: Strict textual uuid4; the adapter validates `pattern`, never `format`.
UUID4_PATTERN = "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$"

#: Five cron fields separated by one space (minute hour day month day-of-week).
CRON_EXPRESSION_PATTERN = "^\\S+ \\S+ \\S+ \\S+ \\S+$"

PARAMETER_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "db_name": {
        "type": "string",
        "description": "Имя базы данных PostgreSQL на сервере стека",
        "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}$",
    },
    "file_name": {
        "type": "string",
        "description": "Имя файла бекапа в каталоге бекапов контейнера",
        "pattern": "^[A-Za-z0-9._-]{1,240}\\.bz2$",
    },
    "transfer_id": {
        "type": "string",
        "description": "Идентификатор завершённой transfer-сессии загрузки файла (идентификатор адаптера вида tr_<32 hex>, не uuid4)",
        "pattern": "^tr_[0-9a-f]{32}$",
    },
    "record_id": {
        "type": "string",
        "description": "Идентификатор записи архивной копии в реестре",
        "format": "uuid",
        "pattern": "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$",
    },
    "schedule_id": {
        "type": "string",
        "description": "Идентификатор записи cron-расписания в реестре",
        "format": "uuid",
        "pattern": "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$",
    },
    "cron_expression": {
        "type": "string",
        "description": "Расписание в формате cron из пяти полей",
        "minLength": 1,
        "maxLength": 100,
        "pattern": "^\\S+ \\S+ \\S+ \\S+ \\S+$",
    },
    "enabled": {
        "type": "boolean",
        "description": "Признак включённости записи расписания",
        "default": True,
    },
    "note": {
        "type": "string",
        "description": "Произвольное примечание к записи реестра",
        "minLength": 0,
        "maxLength": 500,
    },
    "target": {
        "type": "string",
        "description": "Управляемая служба стека",
        "enum": ["postgresql", "onec"],
    },
    "onec_instance": {
        "type": "string",
        "description": "Экземпляр сервера 1С в dual-стеке",
        "enum": ["8.3.19", "8.3.27"],
    },
    "owner": {
        "type": "string",
        "description": "Роль PostgreSQL — владелец создаваемой базы",
        "pattern": "^[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}$",
        "default": "postgres",
    },
    "drop_existing": {
        "type": "boolean",
        "description": "Разрешить удаление существующей базы перед восстановлением",
        "default": False,
    },
    "limit": {
        "type": "integer",
        "description": "Максимальное число записей в ответе",
        "minimum": 1,
        "maximum": 1000,
        "default": 100,
    },
    "offset": {
        "type": "integer",
        "description": "Смещение начала выдачи списка",
        "minimum": 0,
        "maximum": 1000000,
        "default": 0,
    },
}
