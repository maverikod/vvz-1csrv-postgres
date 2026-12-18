"""The 22 commands of the external contour of the 1csrv-postgres server.

Every command declares its parameter schema, the metadata of the standard 9.1.0 and the
parameter relations of the matrix. No command carries product logic: the body of a command
is not implemented and the groups of the contour fill it in their own steps.

The declared values are the snapshot of the matrix TODO
3c71a756-8fbc-4f6c-9885-eb2ab152897d (`pipeline/matrix.yaml` of the matrix branch):
22 commands, 14 parameters, the result contracts and their domain error codes.
"""

from __future__ import annotations

from typing import Any, Tuple

from mcp_proxy_adapter.commands.result import CommandResult, ErrorResult, SuccessResult

from ..downloads import DOMAIN_ERRORS, LinkError, issue_link
from ..settings import ServerSettings
from .base import ContourCommand
from .errors import DOMAIN_ERROR_DATA_SCHEMA, DOMAIN_ERROR_DATA_SCHEMA_EXTENDED

class BackupListCommand(ContourCommand):
    """backup_list: List the backup files of the stack with size and checksum."""

    name = "backup_list"
    descr = "List the backup files of the stack with size and checksum"
    description = "Вернуть список файлов бекапов в каталоге бекапов контейнера с метаданными и ссылкой на запись реестра."
    effect = "read"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "limit",
        "offset",
    )
    required = ()
    return_value = {
        "success": {
            "description": "Список файлов бекапов с метаданными и счётчиками выдачи.",
            "data": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file_name": {
                                    "type": "string",
                                },
                                "file_path": {
                                    "type": "string",
                                    "absolute_path_in_container": True,
                                },
                                "db_name": {
                                    "type": ["string", "null"],
                                },
                                "size_bytes": {
                                    "type": "integer",
                                },
                                "modified_at": {
                                    "type": "string",
                                    "format": "date-time",
                                },
                                "sha256": {
                                    "type": ["string", "null"],
                                },
                                "record_id": {
                                    "type": ["string", "null"],
                                    "format": "uuid4",
                                },
                            },
                            "required": ["file_name", "file_path", "db_name", "size_bytes", "modified_at", "sha256", "record_id"],
                        },
                    },
                    "total_count": {
                        "type": "integer",
                    },
                    "returned_count": {
                        "type": "integer",
                    },
                    "has_more": {
                        "type": "boolean",
                    },
                },
                "required": ["items", "total_count", "returned_count", "has_more"],
            },
        },
    }
    error_cases = {
        "STORAGE_UNAVAILABLE": {
            "code": -32023,
            "message": "Backup directory is unavailable",
            "description": "Каталог бекапов не смонтирован, недоступен или недоступен для чтения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "backup_list",
            "params": {
                "limit": 100,
            },
            "description": "List the first page of backup files",
        },
    )


class BackupCreateCommand(ContourCommand):
    """backup_create: Create a bzip2 pg_dump backup file of one database."""

    name = "backup_create"
    descr = "Create a bzip2 pg_dump backup file of one database"
    description = "Сделать pg_dump указанной базы и записать сжатый bzip2-дамп в каталог бекапов контейнера."
    effect = "write"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "file_name",
    )
    required = (
        "db_name",
    )
    return_value = {
        "success": {
            "description": "Созданный файл бекапа с путём, размером и контрольной суммой.",
            "data": {
                "type": "object",
                "properties": {
                    "file_name": {
                        "type": "string",
                    },
                    "file_path": {
                        "type": "string",
                        "absolute_path_in_container": True,
                    },
                    "db_name": {
                        "type": "string",
                    },
                    "size_bytes": {
                        "type": "integer",
                    },
                    "sha256": {
                        "type": "string",
                    },
                    "created_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "duration_seconds": {
                        "type": "number",
                    },
                },
                "required": ["file_name", "file_path", "db_name", "size_bytes", "sha256", "created_at", "duration_seconds"],
            },
        },
    }
    error_cases = {
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BACKUP_FILE_EXISTS": {
            "code": -32005,
            "message": "Backup file already exists",
            "description": "Файл с указанным именем уже существует, перезапись не выполняется.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BACKUP_FAILED": {
            "code": -32020,
            "message": "Backup command failed",
            "description": "pg_dump завершился ненулевым кодом возврата, файл бекапа не создан.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA_EXTENDED,
        },
        "STORAGE_UNAVAILABLE": {
            "code": -32023,
            "message": "Backup directory is unavailable",
            "description": "Каталог бекапов не смонтирован, недоступен или недоступен для чтения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "backup_create",
            "params": {
                "db_name": "b1",
            },
            "description": "Dump base b1 with a generated file name",
        },
    )


class BackupDownloadLinkCommand(ContourCommand):
    """backup_download_link: Issue a time-limited https download link for one backup file."""

    name = "backup_download_link"
    descr = "Issue a time-limited https download link for one backup file"
    description = "Выдать ссылку на скачивание файла бекапа через собственный https-эндпоинт сервера (не через маршрут /downloads адаптера)."
    effect = "write"
    domains = (
        "backup",
        "security",
    )
    work_functions = (
        "manage_backups",
        "download_files_from_service",
    )
    parameters = (
        "file_name",
    )
    required = (
        "file_name",
    )
    return_value = {
        "success": {
            "description": "Выданная ссылка с идентификатором, сроком жизни и метаданными файла.",
            "data": {
                "type": "object",
                "properties": {
                    "link_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "url": {
                        "type": "string",
                        "absolute_https_url": True,
                    },
                    "file_name": {
                        "type": "string",
                    },
                    "size_bytes": {
                        "type": "integer",
                    },
                    "sha256": {
                        "type": ["string", "null"],
                    },
                    "expires_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "ttl_seconds": {
                        "type": "integer",
                        "setting": "backup_link_ttl_seconds",
                        "default": 3600,
                    },
                    "access_mode": {
                        "type": "string",
                        "const": "link_id",
                    },
                },
                "required": ["link_id", "url", "file_name", "size_bytes", "sha256", "expires_at", "ttl_seconds", "access_mode"],
            },
        },
    }
    error_cases = {
        "BACKUP_FILE_NOT_FOUND": {
            "code": -32004,
            "message": "Backup file not found",
            "description": "Файл с указанным именем отсутствует в каталоге бекапов контейнера.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "LINK_STORE_UNAVAILABLE": {
            "code": -32019,
            "message": "Link store is unavailable",
            "description": "Хранилище выданных ссылок недоступно, ссылка не создаётся.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "STORAGE_UNAVAILABLE": {
            "code": -32023,
            "message": "Backup directory is unavailable",
            "description": "Каталог бекапов не смонтирован, недоступен или недоступен для чтения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "backup_download_link",
            "params": {
                "file_name": "b1-1-08.00.bz2",
            },
            "description": "Issue a link for one backup file",
        },
    )

    async def execute(self, **kwargs: Any) -> CommandResult:
        """Issue the link and prepare the file of the backup for the download.

        The record of the link is written into the store of the links, and the
        file for the download is prepared in the download directory of the
        service: a directory named after the identifier holds a symbolic link
        to the backup file itself.
        """
        settings = ServerSettings.from_env()
        try:
            data = issue_link(settings, str(kwargs["file_name"]))
        except LinkError as exc:
            code, message, condition = DOMAIN_ERRORS[exc.name]
            return ErrorResult(
                message=message,
                code=code,
                details={
                    "domain_code": exc.name,
                    "field": "file_name",
                    "store": "backup_dir" if exc.name != "LINK_STORE_UNAVAILABLE" else "link_store",
                    "when": condition,
                },
            )
        return SuccessResult(data)


class BaseListCommand(ContourCommand):
    """base_list: List the PostgreSQL databases of the stack."""

    name = "base_list"
    descr = "List the PostgreSQL databases of the stack"
    description = "Вернуть список баз данных PostgreSQL на сервере стека."
    effect = "read"
    domains = (
        "operations",
    )
    work_functions = (
        "observe_service",
    )
    parameters = (
        "limit",
        "offset",
    )
    required = ()
    return_value = {
        "success": {
            "description": "Список баз с владельцем, кодировкой, размером и признаком подключений.",
            "data": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "db_name": {
                                    "type": "string",
                                },
                                "owner": {
                                    "type": "string",
                                },
                                "encoding": {
                                    "type": "string",
                                },
                                "size_bytes": {
                                    "type": "integer",
                                },
                                "has_active_connections": {
                                    "type": "boolean",
                                },
                            },
                            "required": ["db_name", "owner", "encoding", "size_bytes", "has_active_connections"],
                        },
                    },
                    "total_count": {
                        "type": "integer",
                    },
                    "returned_count": {
                        "type": "integer",
                    },
                    "has_more": {
                        "type": "boolean",
                    },
                },
                "required": ["items", "total_count", "returned_count", "has_more"],
            },
        },
    }
    error_cases = {
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "base_list",
            "params": {
                "limit": 50,
            },
            "description": "List the first fifty databases",
        },
    )


class BaseCreateCommand(ContourCommand):
    """base_create: Create one empty PostgreSQL database with an optional owner."""

    name = "base_create"
    descr = "Create one empty PostgreSQL database with an optional owner"
    description = "Создать пустую базу данных PostgreSQL."
    effect = "write"
    domains = (
        "operations",
    )
    work_functions = (
        "run_checks_and_commands",
    )
    parameters = (
        "db_name",
        "owner",
    )
    required = (
        "db_name",
    )
    return_value = {
        "success": {
            "description": "Созданная база с владельцем и кодировкой.",
            "data": {
                "type": "object",
                "properties": {
                    "db_name": {
                        "type": "string",
                    },
                    "owner": {
                        "type": "string",
                    },
                    "encoding": {
                        "type": "string",
                    },
                    "created_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["db_name", "owner", "encoding", "created_at"],
            },
        },
    }
    error_cases = {
        "BASE_EXISTS": {
            "code": -32002,
            "message": "Database already exists",
            "description": "База с указанным именем уже существует, и операция не разрешает её удаление.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "ROLE_NOT_FOUND": {
            "code": -32018,
            "message": "PostgreSQL role not found",
            "description": "Роль-владелец создаваемой базы отсутствует в pg_roles.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "base_create",
            "params": {
                "db_name": "b2",
            },
            "description": "Create base b2 owned by postgres",
        },
    )


class BaseDeleteCommand(ContourCommand):
    """base_delete: Drop one PostgreSQL database and all its data."""

    name = "base_delete"
    descr = "Drop one PostgreSQL database and all its data"
    description = "Удалить базу данных PostgreSQL вместе со всеми её данными."
    effect = "delete"
    domains = (
        "operations",
    )
    work_functions = (
        "run_checks_and_commands",
    )
    parameters = (
        "db_name",
    )
    required = (
        "db_name",
    )
    return_value = {
        "success": {
            "description": "Удалённая база с моментом удаления.",
            "data": {
                "type": "object",
                "properties": {
                    "db_name": {
                        "type": "string",
                    },
                    "dropped_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["db_name", "dropped_at"],
            },
        },
    }
    error_cases = {
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_IN_USE": {
            "code": -32003,
            "message": "Database has active connections",
            "description": "У базы есть активные подключения, поэтому DROP DATABASE невозможен.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "base_delete",
            "params": {
                "db_name": "b2",
            },
            "description": "Drop base b2 when no client is connected",
        },
    )


class BaseRestoreFromBackupCommand(ContourCommand):
    """base_restore_from_backup: Restore one database from a backup file of the backup directory."""

    name = "base_restore_from_backup"
    descr = "Restore one database from a backup file of the backup directory"
    description = "Восстановить базу из файла бекапа каталога бекапов контейнера."
    effect = "write"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
        "run_checks_and_commands",
    )
    parameters = (
        "db_name",
        "file_name",
        "drop_existing",
    )
    required = (
        "db_name",
        "file_name",
    )
    return_value = {
        "success": {
            "description": "Восстановленная база с указанием файла и факта пересоздания.",
            "data": {
                "type": "object",
                "properties": {
                    "db_name": {
                        "type": "string",
                    },
                    "file_name": {
                        "type": "string",
                    },
                    "restored_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "duration_seconds": {
                        "type": "number",
                    },
                    "dropped_existing": {
                        "type": "boolean",
                    },
                },
                "required": ["db_name", "file_name", "restored_at", "duration_seconds", "dropped_existing"],
            },
        },
    }
    error_cases = {
        "BACKUP_FILE_NOT_FOUND": {
            "code": -32004,
            "message": "Backup file not found",
            "description": "Файл с указанным именем отсутствует в каталоге бекапов контейнера.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "DUMP_FORMAT_UNSUPPORTED": {
            "code": -32022,
            "message": "Dump format is not supported",
            "description": "Файл не является bzip2-дампом pg_dump, пригодным для восстановления.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_EXISTS": {
            "code": -32002,
            "message": "Database already exists",
            "description": "База с указанным именем уже существует, и операция не разрешает её удаление.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_IN_USE": {
            "code": -32003,
            "message": "Database has active connections",
            "description": "У базы есть активные подключения, поэтому DROP DATABASE невозможен.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "RESTORE_FAILED": {
            "code": -32021,
            "message": "Restore command failed",
            "description": "Восстановление дампа завершилось ненулевым кодом возврата.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA_EXTENDED,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "STORAGE_UNAVAILABLE": {
            "code": -32023,
            "message": "Backup directory is unavailable",
            "description": "Каталог бекапов не смонтирован, недоступен или недоступен для чтения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "base_restore_from_backup",
            "params": {
                "db_name": "b1",
                "file_name": "b1-1-08.00.bz2",
                "drop_existing": True,
            },
            "description": "Restore base b1 from one backup file",
        },
    )


class BaseRestoreFromFileCommand(ContourCommand):
    """base_restore_from_file: Restore one database from a user file delivered by a transfer session."""

    name = "base_restore_from_file"
    descr = "Restore one database from a user file delivered by a transfer session"
    description = "Восстановить базу из файла пользователя, доставленного transfer-сессией (transfer_upload_begin → PUT чанков → transfer_upload_complete)."
    effect = "write"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
        "run_checks_and_commands",
    )
    parameters = (
        "transfer_id",
        "db_name",
        "drop_existing",
    )
    required = (
        "transfer_id",
        "db_name",
    )
    return_value = {
        "success": {
            "description": "Восстановленная база с идентификатором сессии и размером исходного файла.",
            "data": {
                "type": "object",
                "properties": {
                    "db_name": {
                        "type": "string",
                    },
                    "transfer_id": {
                        "type": "string",
                        "format": "tr_ + 32 hex (pattern ^tr_[0-9a-f]{32}$)",
                    },
                    "source_size_bytes": {
                        "type": "integer",
                    },
                    "restored_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "duration_seconds": {
                        "type": "number",
                    },
                    "dropped_existing": {
                        "type": "boolean",
                    },
                },
                "required": ["db_name", "transfer_id", "source_size_bytes", "restored_at", "duration_seconds", "dropped_existing"],
            },
        },
    }
    error_cases = {
        "TRANSFER_NOT_READY": {
            "code": -32006,
            "message": "Transfer session is not ready",
            "description": "Сессия загрузки неизвестна, не завершена или её файл уже удалён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "TRANSFER_CHECKSUM_MISMATCH": {
            "code": -32007,
            "message": "Transfer checksum mismatch",
            "description": "SHA-256 загруженного файла не совпал с заявленным при transfer_upload_begin.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "DUMP_FORMAT_UNSUPPORTED": {
            "code": -32022,
            "message": "Dump format is not supported",
            "description": "Файл не является bzip2-дампом pg_dump, пригодным для восстановления.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_EXISTS": {
            "code": -32002,
            "message": "Database already exists",
            "description": "База с указанным именем уже существует, и операция не разрешает её удаление.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_IN_USE": {
            "code": -32003,
            "message": "Database has active connections",
            "description": "У базы есть активные подключения, поэтому DROP DATABASE невозможен.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "RESTORE_FAILED": {
            "code": -32021,
            "message": "Restore command failed",
            "description": "Восстановление дампа завершилось ненулевым кодом возврата.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA_EXTENDED,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "base_restore_from_file",
            "params": {
                "transfer_id": "tr_6f1c0f5c2b7e4c1a9f0d5a1b2c3d4e5f",
                "db_name": "b1",
                "drop_existing": True,
            },
            "description": "Restore base b1 from an uploaded dump",
        },
    )


class ArchiveRecordListCommand(ContourCommand):
    """archive_record_list: List the archive copy records of the registry."""

    name = "archive_record_list"
    descr = "List the archive copy records of the registry"
    description = "Вернуть список записей архивных копий реестра."
    effect = "read"
    domains = (
        "backup",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "limit",
        "offset",
    )
    required = ()
    return_value = {
        "success": {
            "description": "Список записей архивных копий с признаком наличия файла.",
            "data": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "record_id": {
                                    "type": "string",
                                    "format": "uuid4",
                                },
                                "db_name": {
                                    "type": "string",
                                },
                                "file_name": {
                                    "type": "string",
                                },
                                "file_present": {
                                    "type": "boolean",
                                },
                                "size_bytes": {
                                    "type": ["integer", "null"],
                                },
                                "sha256": {
                                    "type": ["string", "null"],
                                },
                                "note": {
                                    "type": ["string", "null"],
                                },
                                "created_at": {
                                    "type": "string",
                                    "format": "date-time",
                                },
                                "updated_at": {
                                    "type": "string",
                                    "format": "date-time",
                                },
                            },
                            "required": ["record_id", "db_name", "file_name", "file_present", "size_bytes", "sha256", "note", "created_at", "updated_at"],
                        },
                    },
                    "total_count": {
                        "type": "integer",
                    },
                    "returned_count": {
                        "type": "integer",
                    },
                    "has_more": {
                        "type": "boolean",
                    },
                },
                "required": ["items", "total_count", "returned_count", "has_more"],
            },
        },
    }
    error_cases = {
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "archive_record_list",
            "params": {
                "limit": 50,
            },
            "description": "List the first fifty archive records",
        },
    )


class ArchiveRecordGetCommand(ContourCommand):
    """archive_record_get: Get one archive copy record of the registry by its id."""

    name = "archive_record_get"
    descr = "Get one archive copy record of the registry by its id"
    description = "Вернуть одну запись архивной копии по её идентификатору."
    effect = "read"
    domains = (
        "backup",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "record_id",
    )
    required = (
        "record_id",
    )
    return_value = {
        "success": {
            "description": "Одна запись архивной копии со всеми полями.",
            "data": {
                "type": "object",
                "properties": {
                    "record": {
                        "type": "object",
                        "properties": {
                            "record_id": {
                                "type": "string",
                                "format": "uuid4",
                            },
                            "db_name": {
                                "type": "string",
                            },
                            "file_name": {
                                "type": "string",
                            },
                            "file_present": {
                                "type": "boolean",
                            },
                            "size_bytes": {
                                "type": ["integer", "null"],
                            },
                            "sha256": {
                                "type": ["string", "null"],
                            },
                            "note": {
                                "type": ["string", "null"],
                            },
                            "created_at": {
                                "type": "string",
                                "format": "date-time",
                            },
                            "updated_at": {
                                "type": "string",
                                "format": "date-time",
                            },
                        },
                        "required": ["record_id", "db_name", "file_name", "file_present", "size_bytes", "sha256", "note", "created_at", "updated_at"],
                    },
                },
                "required": ["record"],
            },
        },
    }
    error_cases = {
        "RECORD_NOT_FOUND": {
            "code": -32014,
            "message": "Archive record not found",
            "description": "Запись архивной копии с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "archive_record_get",
            "params": {
                "record_id": "2c9a1d64-7f0b-4a3e-9c55-1d2e3f4a5b6c",
            },
            "description": "Read one archive record by id",
        },
    )


class ArchiveRecordCreateCommand(ContourCommand):
    """archive_record_create: Create one archive copy record for an existing backup file."""

    name = "archive_record_create"
    descr = "Create one archive copy record for an existing backup file"
    description = "Создать запись архивной копии, ссылающуюся на существующий файл бекапа."
    effect = "write"
    domains = (
        "backup",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "file_name",
        "note",
    )
    required = (
        "db_name",
        "file_name",
    )
    return_value = {
        "success": {
            "description": "Созданная запись архивной копии с идентификатором.",
            "data": {
                "type": "object",
                "properties": {
                    "record_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "db_name": {
                        "type": "string",
                    },
                    "file_name": {
                        "type": "string",
                    },
                    "created_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["record_id", "db_name", "file_name", "created_at"],
            },
        },
    }
    error_cases = {
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BACKUP_FILE_NOT_FOUND": {
            "code": -32004,
            "message": "Backup file not found",
            "description": "Файл с указанным именем отсутствует в каталоге бекапов контейнера.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "RECORD_DUPLICATE": {
            "code": -32016,
            "message": "Archive record already exists",
            "description": "Запись с тем же file_name уже присутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "archive_record_create",
            "params": {
                "db_name": "b1",
                "file_name": "b1-1-08.00.bz2",
            },
            "description": "Register one existing backup file",
        },
    )


class ArchiveRecordUpdateCommand(ContourCommand):
    """archive_record_update: Update the fields of one archive copy record."""

    name = "archive_record_update"
    descr = "Update the fields of one archive copy record"
    description = "Изменить поля существующей записи архивной копии."
    effect = "write"
    domains = (
        "backup",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "record_id",
        "db_name",
        "file_name",
        "note",
    )
    required = (
        "record_id",
    )
    return_value = {
        "success": {
            "description": "Изменённая запись с перечнем изменённых полей.",
            "data": {
                "type": "object",
                "properties": {
                    "record_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "updated_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "changed_fields": {
                        "type": "array",
                        "items": {
                            "type": "string",
                        },
                    },
                },
                "required": ["record_id", "updated_at", "changed_fields"],
            },
        },
    }
    error_cases = {
        "RECORD_NOT_FOUND": {
            "code": -32014,
            "message": "Archive record not found",
            "description": "Запись архивной копии с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BACKUP_FILE_NOT_FOUND": {
            "code": -32004,
            "message": "Backup file not found",
            "description": "Файл с указанным именем отсутствует в каталоге бекапов контейнера.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "RECORD_DUPLICATE": {
            "code": -32016,
            "message": "Archive record already exists",
            "description": "Запись с тем же file_name уже присутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "archive_record_update",
            "params": {
                "record_id": "2c9a1d64-7f0b-4a3e-9c55-1d2e3f4a5b6c",
                "note": "weekly full dump",
            },
            "description": "Change the note of one archive record",
        },
    )


class ArchiveRecordDeleteCommand(ContourCommand):
    """archive_record_delete: Delete one archive copy record without touching its file."""

    name = "archive_record_delete"
    descr = "Delete one archive copy record without touching its file"
    description = "Удалить запись архивной копии из реестра."
    effect = "delete"
    domains = (
        "backup",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "record_id",
    )
    required = (
        "record_id",
    )
    return_value = {
        "success": {
            "description": "Удалённая запись с моментом удаления.",
            "data": {
                "type": "object",
                "properties": {
                    "record_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "deleted_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["record_id", "deleted_at"],
            },
        },
    }
    error_cases = {
        "RECORD_NOT_FOUND": {
            "code": -32014,
            "message": "Archive record not found",
            "description": "Запись архивной копии с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "archive_record_delete",
            "params": {
                "record_id": "2c9a1d64-7f0b-4a3e-9c55-1d2e3f4a5b6c",
            },
            "description": "Remove one archive record from the registry",
        },
    )


class CronScheduleListCommand(ContourCommand):
    """cron_schedule_list: List the cron schedule records of the registry."""

    name = "cron_schedule_list"
    descr = "List the cron schedule records of the registry"
    description = "Вернуть список записей cron-расписаний реестра."
    effect = "read"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "enabled",
        "limit",
        "offset",
    )
    required = ()
    return_value = {
        "success": {
            "description": "Список записей расписаний с признаком включённости.",
            "data": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "schedule_id": {
                                    "type": "string",
                                    "format": "uuid4",
                                },
                                "db_name": {
                                    "type": ["string", "null"],
                                },
                                "cron_expression": {
                                    "type": "string",
                                },
                                "enabled": {
                                    "type": "boolean",
                                },
                                "note": {
                                    "type": ["string", "null"],
                                },
                                "created_at": {
                                    "type": "string",
                                    "format": "date-time",
                                },
                                "updated_at": {
                                    "type": "string",
                                    "format": "date-time",
                                },
                            },
                            "required": ["schedule_id", "db_name", "cron_expression", "enabled", "note", "created_at", "updated_at"],
                        },
                    },
                    "total_count": {
                        "type": "integer",
                    },
                    "returned_count": {
                        "type": "integer",
                    },
                    "has_more": {
                        "type": "boolean",
                    },
                },
                "required": ["items", "total_count", "returned_count", "has_more"],
            },
        },
    }
    error_cases = {
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "cron_schedule_list",
            "params": {
                "enabled": True,
            },
            "description": "List the enabled schedules only",
        },
    )


class CronScheduleGetCommand(ContourCommand):
    """cron_schedule_get: Get one cron schedule record of the registry by its id."""

    name = "cron_schedule_get"
    descr = "Get one cron schedule record of the registry by its id"
    description = "Вернуть одну запись cron-расписания по её идентификатору."
    effect = "read"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "schedule_id",
    )
    required = (
        "schedule_id",
    )
    return_value = {
        "success": {
            "description": "Одна запись расписания со всеми полями.",
            "data": {
                "type": "object",
                "properties": {
                    "schedule": {
                        "type": "object",
                        "properties": {
                            "schedule_id": {
                                "type": "string",
                                "format": "uuid4",
                            },
                            "db_name": {
                                "type": ["string", "null"],
                            },
                            "cron_expression": {
                                "type": "string",
                            },
                            "enabled": {
                                "type": "boolean",
                            },
                            "note": {
                                "type": ["string", "null"],
                            },
                            "created_at": {
                                "type": "string",
                                "format": "date-time",
                            },
                            "updated_at": {
                                "type": "string",
                                "format": "date-time",
                            },
                        },
                        "required": ["schedule_id", "db_name", "cron_expression", "enabled", "note", "created_at", "updated_at"],
                    },
                },
                "required": ["schedule"],
            },
        },
    }
    error_cases = {
        "SCHEDULE_NOT_FOUND": {
            "code": -32015,
            "message": "Cron schedule not found",
            "description": "Запись cron-расписания с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "cron_schedule_get",
            "params": {
                "schedule_id": "8d3f5b21-0c6a-4e7b-9f18-2a3b4c5d6e7f",
            },
            "description": "Read one schedule record by id",
        },
    )


class CronScheduleCreateCommand(ContourCommand):
    """cron_schedule_create: Create one cron schedule record of the registry."""

    name = "cron_schedule_create"
    descr = "Create one cron schedule record of the registry"
    description = "Создать запись cron-расписания резервного копирования."
    effect = "write"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "db_name",
        "cron_expression",
        "enabled",
        "note",
    )
    required = (
        "cron_expression",
    )
    return_value = {
        "success": {
            "description": "Созданная запись расписания с идентификатором.",
            "data": {
                "type": "object",
                "properties": {
                    "schedule_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "db_name": {
                        "type": ["string", "null"],
                    },
                    "cron_expression": {
                        "type": "string",
                    },
                    "enabled": {
                        "type": "boolean",
                    },
                    "created_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["schedule_id", "db_name", "cron_expression", "enabled", "created_at"],
            },
        },
    }
    error_cases = {
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "SCHEDULE_DUPLICATE": {
            "code": -32017,
            "message": "Cron schedule already exists",
            "description": "Расписание с той же парой db_name и cron_expression уже присутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "cron_schedule_create",
            "params": {
                "db_name": "b1",
                "cron_expression": "0 8-20/2 * * *",
            },
            "description": "Schedule dumps of base b1 every two hours",
        },
    )


class CronScheduleUpdateCommand(ContourCommand):
    """cron_schedule_update: Update the fields of one cron schedule record."""

    name = "cron_schedule_update"
    descr = "Update the fields of one cron schedule record"
    description = "Изменить поля существующей записи cron-расписания."
    effect = "write"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "schedule_id",
        "db_name",
        "cron_expression",
        "enabled",
        "note",
    )
    required = (
        "schedule_id",
    )
    return_value = {
        "success": {
            "description": "Изменённая запись расписания с перечнем изменённых полей.",
            "data": {
                "type": "object",
                "properties": {
                    "schedule_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "updated_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                    "changed_fields": {
                        "type": "array",
                        "items": {
                            "type": "string",
                        },
                    },
                },
                "required": ["schedule_id", "updated_at", "changed_fields"],
            },
        },
    }
    error_cases = {
        "SCHEDULE_NOT_FOUND": {
            "code": -32015,
            "message": "Cron schedule not found",
            "description": "Запись cron-расписания с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "BASE_NOT_FOUND": {
            "code": -32001,
            "message": "Database not found",
            "description": "База с указанным именем отсутствует в pg_database сервера стека.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "SCHEDULE_DUPLICATE": {
            "code": -32017,
            "message": "Cron schedule already exists",
            "description": "Расписание с той же парой db_name и cron_expression уже присутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "cron_schedule_update",
            "params": {
                "schedule_id": "8d3f5b21-0c6a-4e7b-9f18-2a3b4c5d6e7f",
                "enabled": False,
            },
            "description": "Disable one schedule record",
        },
    )


class CronScheduleDeleteCommand(ContourCommand):
    """cron_schedule_delete: Delete one cron schedule record of the registry."""

    name = "cron_schedule_delete"
    descr = "Delete one cron schedule record of the registry"
    description = "Удалить запись cron-расписания из реестра."
    effect = "delete"
    domains = (
        "backup",
        "operations",
    )
    work_functions = (
        "manage_backups",
    )
    parameters = (
        "schedule_id",
    )
    required = (
        "schedule_id",
    )
    return_value = {
        "success": {
            "description": "Удалённая запись расписания с моментом удаления.",
            "data": {
                "type": "object",
                "properties": {
                    "schedule_id": {
                        "type": "string",
                        "format": "uuid4",
                    },
                    "deleted_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["schedule_id", "deleted_at"],
            },
        },
    }
    error_cases = {
        "SCHEDULE_NOT_FOUND": {
            "code": -32015,
            "message": "Cron schedule not found",
            "description": "Запись cron-расписания с указанным идентификатором отсутствует в реестре.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "REGISTRY_UNAVAILABLE": {
            "code": -32013,
            "message": "Registry is unavailable",
            "description": "Файл реестра архивных копий и расписаний недоступен или повреждён.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "cron_schedule_delete",
            "params": {
                "schedule_id": "8d3f5b21-0c6a-4e7b-9f18-2a3b4c5d6e7f",
            },
            "description": "Remove one schedule record from the registry",
        },
    )


class ServiceStartCommand(ContourCommand):
    """service_start: Start one stack service: PostgreSQL or a 1C server instance."""

    name = "service_start"
    descr = "Start one stack service: PostgreSQL or a 1C server instance"
    description = "Запустить службу стека: PostgreSQL или сервер 1С."
    effect = "execute"
    domains = (
        "operations",
    )
    work_functions = (
        "operate_service",
    )
    parameters = (
        "target",
        "onec_instance",
    )
    required = (
        "target",
    )
    return_value = {
        "success": {
            "description": "Запущенная служба с моментом запуска.",
            "data": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                    },
                    "onec_instance": {
                        "type": ["string", "null"],
                    },
                    "action": {
                        "type": "string",
                        "const": "start",
                    },
                    "started_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["target", "onec_instance", "action", "started_at"],
            },
        },
    }
    error_cases = {
        "SERVICE_ALREADY_RUNNING": {
            "code": -32010,
            "message": "Service is already running",
            "description": "Служба уже запущена, повторный запуск не выполняется.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "ONEC_UNAVAILABLE": {
            "code": -32009,
            "message": "1C server is unavailable",
            "description": "Экземпляр ragent не отвечает или не найден в стеке.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "service_start",
            "params": {
                "target": "postgresql",
            },
            "description": "Start PostgreSQL of the stack",
        },
    )


class ServiceStopCommand(ContourCommand):
    """service_stop: Stop one stack service: PostgreSQL or a 1C server instance."""

    name = "service_stop"
    descr = "Stop one stack service: PostgreSQL or a 1C server instance"
    description = "Остановить службу стека: PostgreSQL или сервер 1С."
    effect = "execute"
    domains = (
        "operations",
    )
    work_functions = (
        "operate_service",
    )
    parameters = (
        "target",
        "onec_instance",
    )
    required = (
        "target",
    )
    return_value = {
        "success": {
            "description": "Остановленная служба с моментом остановки.",
            "data": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                    },
                    "onec_instance": {
                        "type": ["string", "null"],
                    },
                    "action": {
                        "type": "string",
                        "const": "stop",
                    },
                    "stopped_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["target", "onec_instance", "action", "stopped_at"],
            },
        },
    }
    error_cases = {
        "SERVICE_NOT_RUNNING": {
            "code": -32011,
            "message": "Service is not running",
            "description": "Служба не запущена, остановка или перезапуск не выполняются.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "ONEC_UNAVAILABLE": {
            "code": -32009,
            "message": "1C server is unavailable",
            "description": "Экземпляр ragent не отвечает или не найден в стеке.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "service_stop",
            "params": {
                "target": "onec",
                "onec_instance": "8.3.27",
            },
            "description": "Stop the 1C 8.3.27 instance",
        },
    )


class ServiceRestartCommand(ContourCommand):
    """service_restart: Restart one stack service: PostgreSQL or a 1C server instance."""

    name = "service_restart"
    descr = "Restart one stack service: PostgreSQL or a 1C server instance"
    description = "Перезапустить службу стека: PostgreSQL или сервер 1С."
    effect = "execute"
    domains = (
        "operations",
    )
    work_functions = (
        "operate_service",
    )
    parameters = (
        "target",
        "onec_instance",
    )
    required = (
        "target",
    )
    return_value = {
        "success": {
            "description": "Перезапущенная служба с моментом перезапуска.",
            "data": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                    },
                    "onec_instance": {
                        "type": ["string", "null"],
                    },
                    "action": {
                        "type": "string",
                        "const": "restart",
                    },
                    "restarted_at": {
                        "type": "string",
                        "format": "date-time",
                    },
                },
                "required": ["target", "onec_instance", "action", "restarted_at"],
            },
        },
    }
    error_cases = {
        "SERVICE_NOT_RUNNING": {
            "code": -32011,
            "message": "Service is not running",
            "description": "Служба не запущена, остановка или перезапуск не выполняются.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершились ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "ONEC_UNAVAILABLE": {
            "code": -32009,
            "message": "1C server is unavailable",
            "description": "Экземпляр ragent не отвечает или не найден в стеке.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "OPERATION_IN_PROGRESS": {
            "code": -32012,
            "message": "Another operation is in progress",
            "description": "Глобальная блокировка операций занята другой изменяющей командой.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "service_restart",
            "params": {
                "target": "postgresql",
            },
            "description": "Restart PostgreSQL of the stack",
        },
    )


class ServiceStatusCommand(ContourCommand):
    """service_status: Read the state of one stack service: PostgreSQL or 1C."""

    name = "service_status"
    descr = "Read the state of one stack service: PostgreSQL or 1C"
    description = "Вернуть состояние службы стека: PostgreSQL или сервер 1С."
    effect = "read"
    domains = (
        "operations",
    )
    work_functions = (
        "observe_service",
    )
    parameters = (
        "target",
        "onec_instance",
    )
    required = (
        "target",
    )
    return_value = {
        "success": {
            "description": "Состояние службы; остановленная служба — успешный результат с running false.",
            "data": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                    },
                    "onec_instance": {
                        "type": ["string", "null"],
                    },
                    "running": {
                        "type": "boolean",
                    },
                    "pid": {
                        "type": ["integer", "null"],
                    },
                    "started_at": {
                        "type": ["string", "null"],
                        "format": "date-time",
                    },
                    "version": {
                        "type": ["string", "null"],
                    },
                    "details": {
                        "type": "object",
                    },
                },
                "required": ["target", "onec_instance", "running", "pid", "started_at", "version", "details"],
            },
        },
    }
    error_cases = {
        "POSTGRES_UNAVAILABLE": {
            "code": -32008,
            "message": "PostgreSQL is unavailable",
            "description": "Сервер PostgreSQL не отвечает: psql или pg_ctl завершился ошибкой соединения.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
        "ONEC_UNAVAILABLE": {
            "code": -32009,
            "message": "1C server is unavailable",
            "description": "Экземпляр ragent не отвечает или не найден в стеке.",
            "data_schema": DOMAIN_ERROR_DATA_SCHEMA,
        },
    }
    usage_examples = (
        {
            "command": "service_status",
            "params": {
                "target": "postgresql",
            },
            "description": "Read the PostgreSQL state of the stack",
        },
    )

CONTOUR_COMMANDS: Tuple[type, ...] = (
    BackupListCommand,
    BackupCreateCommand,
    BackupDownloadLinkCommand,
    BaseListCommand,
    BaseCreateCommand,
    BaseDeleteCommand,
    BaseRestoreFromBackupCommand,
    BaseRestoreFromFileCommand,
    ArchiveRecordListCommand,
    ArchiveRecordGetCommand,
    ArchiveRecordCreateCommand,
    ArchiveRecordUpdateCommand,
    ArchiveRecordDeleteCommand,
    CronScheduleListCommand,
    CronScheduleGetCommand,
    CronScheduleCreateCommand,
    CronScheduleUpdateCommand,
    CronScheduleDeleteCommand,
    ServiceStartCommand,
    ServiceStopCommand,
    ServiceRestartCommand,
    ServiceStatusCommand,
)


def register_contour_commands(registry: Any) -> None:
    """Register every contour command as a custom command of the adapter."""
    for command_class in CONTOUR_COMMANDS:
        registry.register(command_class, "custom")
