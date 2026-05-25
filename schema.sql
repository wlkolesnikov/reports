-- Схема базы данных для системы учёта приборов охраны
-- Версия: 1.0 (на основе утверждённой структуры Excel)

-- Включение поддержки внешних ключей
PRAGMA foreign_keys = ON;

-- 1. Справочник проектов
-- Варианты: ET-01, mx840, вне проекта
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- Например: "ET-01"
);

-- 2. Справочник отделений ГОСБ
-- Варианты: Адыгейское отделение №8620, Дагестанское отделение №8590 и т.д.
CREATE TABLE IF NOT EXISTS gosb_departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- Полное название отделения
);

-- 3. Справочник объектов размещения
-- Варианты: Сторонняя организация, № филиала (например, "8620")
CREATE TABLE IF NOT EXISTS placement_objects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- "Сторонняя организация" или номер филиала
);

-- 4. Справочник типов объектов
-- Варианты: ВСП, КИЦ, Кампус, УС
CREATE TABLE IF NOT EXISTS object_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE -- Код типа: "ВСП", "КИЦ" и т.д.
);

-- 5. Справочник моделей приборов
-- Варианты: STEMAX MX820, STEMAX MX810, STEMAX SX410, STEMAX TX440, Мираж-GE-iX-01, STEMAX MX840
CREATE TABLE IF NOT EXISTS device_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- Название модели
);

-- 6. Справочник каналов связи
-- Варианты: СДМАН+ПКС, СДМАН, Интернет с DHCP, ВСП, Канал собственника Интернет, ВПН
CREATE TABLE IF NOT EXISTS communication_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- Название канала
);

-- 7. Справочник статусов
-- Варианты: Подключен, Установлен, Демонтирован
CREATE TABLE IF NOT EXISTS device_statuses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE -- Название статуса
);

-- 8. Основная таблица приборов
CREATE TABLE IF NOT EXISTS devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- Ссылки на справочники
    project_id INTEGER NOT NULL,
    gosb_department_id INTEGER NOT NULL,
    placement_object_id INTEGER NOT NULL,
    object_type_id INTEGER NOT NULL,
    model_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    status_id INTEGER NOT NULL,
    
    -- Уникальные данные прибора
    serial_number TEXT NOT NULL UNIQUE, -- Серийный номер
    mac_address TEXT UNIQUE,            -- MAC-адрес (может вычисляться или храниться)
    
    -- Данные объекта
    object_name TEXT NOT NULL,          -- Наименование объекта (уникальный номер для УС или текст)
    address TEXT NOT NULL,              -- Почтовый адрес
    
    -- Дополнительно
    comment TEXT,                       -- Комментарий ПБ ГОСБ
    install_date DATE,                  -- Дата выполнения (подключения)
    
    -- Метаданные
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    -- Внешние ключи
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (gosb_department_id) REFERENCES gosb_departments(id),
    FOREIGN KEY (placement_object_id) REFERENCES placement_objects(id),
    FOREIGN KEY (object_type_id) REFERENCES object_types(id),
    FOREIGN KEY (model_id) REFERENCES device_models(id),
    FOREIGN KEY (channel_id) REFERENCES communication_channels(id),
    FOREIGN KEY (status_id) REFERENCES device_statuses(id)
);

-- Индексы для ускорения поиска
CREATE INDEX IF NOT EXISTS idx_devices_serial ON devices(serial_number);
CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac_address);
CREATE INDEX IF NOT EXISTS idx_devices_gosb ON devices(gosb_department_id);
CREATE INDEX IF NOT EXISTS idx_devices_status ON devices(status_id);

-- 9. Таблица событий (журнал изменений/тревог)
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,       -- Тип события (например: "change_status", "alarm", "maintenance")
    event_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    description TEXT,               -- Описание события
    resolved BOOLEAN DEFAULT 0,     -- Флаг устранения (для тревог/проблем)
    
    FOREIGN KEY (device_id) REFERENCES devices(id)
);

-- Индекс для быстрого поиска событий по прибору
CREATE INDEX IF NOT EXISTS idx_events_device ON events(device_id);
