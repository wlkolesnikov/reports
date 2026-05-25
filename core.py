"""Ядро системы: работа с БД, импорт/экспорт, логирование."""

import sqlite3
import csv
import logging
import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from contextlib import contextmanager

import config

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(config.LOG_PATH, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def serial_to_mac(serial: str) -> str:
    """
    Преобразование серийного номера в MAC-адрес по формуле Excel:
    "40:00:"&ПСТР(ДЕС.В.ШЕСТН(B2;8);7;2)&":"&ПСТР(ДЕС.В.ШЕСТН(B2;8);5;2)&":"&
    ПСТР(ДЕС.В.ШЕСТН(B2;8);3;2)&":"&ПСТР(ДЕС.В.ШЕСТН(B2;8);1;2)
    
    ДЕС.В.ШЕСТН - перевод из десятичной в шестнадцатеричную систему (8 символов)
    ПСТР(...; N; 2) - взять 2 символа начиная с позиции N (с конца строки)
    """
    try:
        # Переводим серийный номер из строки в целое число
        serial_int = int(serial)
        # Конвертируем в шестнадцатеричную строку (8 символов, с ведущими нулями)
        hex_str = f"{serial_int:08X}"
        # Формируем MAC-адрес по правилу: берем пары символов с конца
        # Позиции в Excel считаются с начала строки, но ПСТР с позициями 7,5,3,1 
        # для 8-символьной строки означает:
        # 7-я позиция с начала = предпоследняя пара (символы 6-7, 0-indexed)
        # Формула Excel: ПСТР(...;7;2) берет символы 7 и 8 (1-indexed)
        mac_part1 = hex_str[6:8]  # символы 7-8
        mac_part2 = hex_str[4:6]  # символы 5-6
        mac_part3 = hex_str[2:4]  # символы 3-4
        mac_part4 = hex_str[0:2]  # символы 1-2
        return f"40:00:{mac_part1}:{mac_part2}:{mac_part3}:{mac_part4}"
    except (ValueError, TypeError):
        return ""


class Database:
    """Управление базой данных SQLite."""

    def __init__(self):
        self.db_path = config.DB_PATH
        self._init_schema()
        self._populate_dictionaries()

    @contextmanager
    def get_connection(self):
        """Контекстный менеджер для подключения к БД."""
        conn = sqlite3.connect(self.db_path, timeout=config.DB_TIMEOUT)
        conn.execute("PRAGMA foreign_keys = ON")
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Ошибка транзакции: {e}")
            raise
        finally:
            conn.close()

    def _init_schema(self):
        """Создание схемы БД из файла schema.sql."""
        if not config.SCHEMA_PATH.exists():
            logger.error(f"Файл схемы не найден: {config.SCHEMA_PATH}")
            raise FileNotFoundError(f"Schema file not found: {config.SCHEMA_PATH}")
        
        with open(config.SCHEMA_PATH, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        
        with self.get_connection() as conn:
            conn.executescript(schema_sql)
        logger.info("Схема БД инициализирована из schema.sql")

    def _populate_dictionaries(self):
        """Предзаполнение справочников данными из config."""
        with self.get_connection() as conn:
            # Проекты
            for name in config.PROJECTS:
                conn.execute("INSERT OR IGNORE INTO projects (name) VALUES (?)", (name,))
            
            # Отделения ГОСБ
            for name in config.GOSB_DEPARTMENTS:
                conn.execute("INSERT OR IGNORE INTO gosb_departments (name) VALUES (?)", (name,))
            
            # Типы объектов
            for name in config.OBJECT_TYPES:
                conn.execute("INSERT OR IGNORE INTO object_types (code) VALUES (?)", (name,))
            
            # Модели приборов
            for name in config.MODELS:
                conn.execute("INSERT OR IGNORE INTO device_models (name) VALUES (?)", (name,))
            
            # Каналы связи
            for name in config.CHANNELS:
                conn.execute("INSERT OR IGNORE INTO communication_channels (name) VALUES (?)", (name,))
            
            # Статусы
            for name in config.STATUSES:
                conn.execute("INSERT OR IGNORE INTO device_statuses (name) VALUES (?)", (name,))
        
        logger.info("Справочники предзаполнены")

    # --- Методы для получения ID из справочников ---
    def _get_dict_id(self, table: str, column: str, value: str) -> Optional[int]:
        """Получить ID записи из справочника по значению."""
        with self.get_connection() as conn:
            cursor = conn.execute(f"SELECT id FROM {table} WHERE {column} = ?", (value,))
            row = cursor.fetchone()
            return row["id"] if row else None

    def _get_or_create_dict(self, table: str, column: str, value: str) -> int:
        """Получить или создать запись в справочнике."""
        existing = self._get_dict_id(table, column, value)
        if existing:
            return existing
        
        with self.get_connection() as conn:
            cursor = conn.execute(f"INSERT INTO {table} ({column}) VALUES (?)", (value,))
            return cursor.lastrowid

    # --- CRUD для приборов ---
    def add_device(self, data: Dict[str, str]) -> int:
        """
        Добавить прибор в базу данных.
        data: словарь с ключами из CSV_COLUMNS
        """
        # Получаем или создаем записи в справочниках
        project_id = self._get_or_create_dict("projects", "name", data.get("project", ""))
        gosb_id = self._get_or_create_dict("gosb_departments", "name", data.get("gosb", ""))
        placement_id = self._get_or_create_dict("placement_objects", "name", data.get("placement_object", ""))
        object_type_id = self._get_or_create_dict("object_types", "code", data.get("object_type", ""))
        model_id = self._get_or_create_dict("device_models", "name", data.get("model", ""))
        channel_id = self._get_or_create_dict("communication_channels", "name", data.get("channel", ""))
        status_id = self._get_or_create_dict("device_statuses", "name", data.get("status", ""))
        
        # Вычисляем MAC-адрес из серийного номера
        serial = data.get("serial_number", "").strip()
        mac_address = serial_to_mac(serial) if serial else ""
        
        with self.get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO devices (
                    serial_number, mac_address,
                    project_id, gosb_department_id, placement_object_id,
                    object_type_id, model_id, channel_id, status_id,
                    object_name, address, comment, install_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                serial,
                mac_address,
                project_id,
                gosb_id,
                placement_id,
                object_type_id,
                model_id,
                channel_id,
                status_id,
                data.get("object_name", "").strip(),
                data.get("address", "").strip(),
                data.get("comment", "").strip() or None,
                data.get("install_date", "").strip() or None,
            ))
            return cursor.lastrowid

    def get_all_devices(self) -> List[Dict]:
        """Получить все приборы с расшифровкой справочников."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                SELECT 
                    d.id,
                    d.serial_number,
                    d.mac_address,
                    p.name as project,
                    g.name as gosb,
                    po.name as placement_object,
                    ot.code as object_type,
                    dm.name as model,
                    cc.name as channel,
                    ds.name as status,
                    d.object_name,
                    d.address,
                    d.comment,
                    d.install_date,
                    d.created_at,
                    d.updated_at
                FROM devices d
                JOIN projects p ON d.project_id = p.id
                JOIN gosb_departments g ON d.gosb_department_id = g.id
                JOIN placement_objects po ON d.placement_object_id = po.id
                JOIN object_types ot ON d.object_type_id = ot.id
                JOIN device_models dm ON d.model_id = dm.id
                JOIN communication_channels cc ON d.channel_id = cc.id
                JOIN device_statuses ds ON d.status_id = ds.id
                ORDER BY d.created_at DESC
            """)
            return [dict(row) for row in cursor.fetchall()]

    def search_devices(self, serial_filter: str = "") -> List[Dict]:
        """Поиск приборов по серийному номеру."""
        with self.get_connection() as conn:
            if serial_filter:
                cursor = conn.execute("""
                    SELECT 
                        d.id, d.serial_number, d.mac_address,
                        p.name as project, g.name as gosb,
                        dm.name as model, ds.name as status,
                        d.object_name, d.address
                    FROM devices d
                    JOIN projects p ON d.project_id = p.id
                    JOIN gosb_departments g ON d.gosb_department_id = g.id
                    JOIN device_models dm ON d.model_id = dm.id
                    JOIN device_statuses ds ON d.status_id = ds.id
                    WHERE d.serial_number LIKE ?
                    ORDER BY d.serial_number
                """, (f"%{serial_filter}%",))
            else:
                cursor = conn.execute("""
                    SELECT 
                        d.id, d.serial_number, d.mac_address,
                        p.name as project, g.name as gosb,
                        dm.name as model, ds.name as status,
                        d.object_name, d.address
                    FROM devices d
                    JOIN projects p ON d.project_id = p.id
                    JOIN gosb_departments g ON d.gosb_department_id = g.id
                    JOIN device_models dm ON d.model_id = dm.id
                    JOIN device_statuses ds ON d.status_id = ds.id
                    ORDER BY d.serial_number
                """)
            return [dict(row) for row in cursor.fetchall()]

    def log_event(self, device_id: int, event_type: str, description: str = "") -> int:
        """Записать событие в журнал."""
        with self.get_connection() as conn:
            cursor = conn.execute("""
                INSERT INTO events (device_id, event_type, description)
                VALUES (?, ?, ?)
            """, (device_id, event_type, description))
            return cursor.lastrowid


class CSVImporter:
    """Импорт данных из CSV с валидацией."""

    def __init__(self, db: Database):
        self.db = db
        self.errors = []

    def import_from_csv(self, filepath: str) -> Tuple[int, int]:
        """
        Импорт приборов из CSV (формат Excel).
        Возвращает (успешно, ошибок).
        """
        success_count = 0
        self.errors = []

        try:
            with open(filepath, "r", encoding=config.CSV_ENCODING) as f:
                reader = csv.DictReader(f, delimiter=config.CSV_DELIMITER)
                
                # Проверка наличия обязательных колонок
                required_cols = set(config.CSV_COLUMNS.values())
                if not reader.fieldnames:
                    raise ValueError("CSV файл пуст или некорректен")
                
                available_cols = set(reader.fieldnames)
                missing = required_cols - available_cols
                if missing:
                    raise ValueError(f"Отсутствуют колонки: {missing}")
                
                for i, row in enumerate(reader, start=2):
                    try:
                        # Валидация серийного номера
                        serial = row.get(config.CSV_COLUMNS["serial_number"], "").strip()
                        if not serial:
                            raise ValueError("Отсутствует серийный номер")
                        
                        # Преобразуем в формат для БД
                        device_data = {
                            "project": row.get(config.CSV_COLUMNS["project"], "").strip(),
                            "gosb": row.get(config.CSV_COLUMNS["gosb"], "").strip(),
                            "placement_object": row.get(config.CSV_COLUMNS["placement_object"], "").strip(),
                            "object_type": row.get(config.CSV_COLUMNS["object_type"], "").strip(),
                            "object_name": row.get(config.CSV_COLUMNS["object_name"], "").strip(),
                            "address": row.get(config.CSV_COLUMNS["address"], "").strip(),
                            "model": row.get(config.CSV_COLUMNS["model"], "").strip(),
                            "channel": row.get(config.CSV_COLUMNS["channel"], "").strip(),
                            "comment": row.get(config.CSV_COLUMNS["comment"], "").strip(),
                            "status": row.get(config.CSV_COLUMNS["status"], "").strip(),
                            "install_date": row.get(config.CSV_COLUMNS["install_date"], "").strip(),
                            "serial_number": serial,
                        }
                        
                        device_id = self.db.add_device(device_data)
                        self.db.log_event(device_id, "import", f"Импортирован из CSV: {filepath}")
                        success_count += 1
                        
                    except Exception as e:
                        error_msg = f"Строка {i}: {e}"
                        self.errors.append(error_msg)
                        logger.warning(error_msg)
                        
        except Exception as e:
            logger.error(f"Ошибка чтения файла: {e}")
            raise

        logger.info(f"Импорт завершен: {success_count} успешно, {len(self.errors)} ошибок")
        return success_count, len(self.errors)


class DataExporter:
    """Экспорт данных в различные форматы."""

    @staticmethod
    def to_csv(data: List[Dict], filepath: str) -> None:
        """Экспорт в CSV."""
        if not data:
            return
        with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys(), delimiter=config.CSV_DELIMITER)
            writer.writeheader()
            writer.writerows(data)
        logger.info(f"Данные экспортированы в CSV: {filepath}")

    @staticmethod
    def to_markdown(data: List[Dict], filepath: str) -> None:
        """Экспорт в Markdown."""
        if not data:
            return
        columns = list(data[0].keys())
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("| " + " | ".join(columns) + " |\n")
            f.write("| " + " | ".join(["---"] * len(columns)) + " |\n")
            for row in data:
                f.write("| " + " | ".join(str(row[col]) for col in columns) + " |\n")
        logger.info(f"Данные экспортированы в Markdown: {filepath}")
