"""Главное окно приложения и точка входа."""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Optional

import config
from core import Database, CSVImporter, DataExporter


class Application(tk.Tk):
    """Главное окно приложения."""

    def __init__(self):
        super().__init__()
        self.title("Учёт и мониторинг приборов охраны")
        self.geometry("1200x700")

        self.db = Database()
        self.importer = CSVImporter(self.db)

        self._create_widgets()
        self._load_devices()

    def _create_widgets(self):
        """Создание элементов интерфейса."""
        # Верхняя панель с кнопками
        toolbar = ttk.Frame(self)
        toolbar.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)

        ttk.Button(toolbar, text="Импорт CSV", command=self._import_csv).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Обновить", command=self._load_devices).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Экспорт CSV", command=self._export_csv).pack(side=tk.LEFT, padx=2)
        ttk.Button(toolbar, text="Экспорт MD", command=self._export_markdown).pack(side=tk.LEFT, padx=2)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=5)
        
        ttk.Label(toolbar, text="Фильтр по серийному номеру:").pack(side=tk.LEFT, padx=(0, 5))
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *args: self._load_devices())
        ttk.Entry(toolbar, textvariable=self.filter_var, width=30).pack(side=tk.LEFT)

        # Таблица приборов
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns = ("serial", "mac", "project", "gosb", "model", "status", "object_name", "address", "install_date")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        
        self.tree.heading("serial", text="Серийный номер")
        self.tree.heading("mac", text="MAC-адрес")
        self.tree.heading("project", text="Проект")
        self.tree.heading("gosb", text="ГОСБ")
        self.tree.heading("model", text="Модель")
        self.tree.heading("status", text="Статус")
        self.tree.heading("object_name", text="Объект")
        self.tree.heading("address", text="Адрес")
        self.tree.heading("install_date", text="Дата установки")

        self.tree.column("serial", width=120)
        self.tree.column("mac", width=140)
        self.tree.column("project", width=80)
        self.tree.column("gosb", width=150)
        self.tree.column("model", width=120)
        self.tree.column("status", width=90)
        self.tree.column("object_name", width=150)
        self.tree.column("address", width=200)
        self.tree.column("install_date", width=100)

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Статус бар
        self.status_var = tk.StringVar(value="Готов")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _load_devices(self):
        """Загрузка списка приборов в таблицу."""
        for item in self.tree.get_children():
            self.tree.delete(item)

        filter_text = self.filter_var.get().strip()
        devices = self.db.search_devices(filter_text)

        count = 0
        for dev in devices:
            self.tree.insert("", tk.END, values=(
                dev["serial_number"],
                dev["mac_address"] or "",
                dev["project"],
                dev["gosb"],
                dev["model"],
                dev["status"],
                dev["object_name"],
                dev["address"],
                dev["install_date"] or ""
            ))
            count += 1

        self.status_var.set(f"Показано приборов: {count}")

    def _import_csv(self):
        """Импорт данных из CSV файла."""
        filepath = filedialog.askopenfilename(
            title="Выберите CSV файл",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")]
        )
        if not filepath:
            return

        try:
            success, errors = self.importer.import_from_csv(filepath)
            msg = f"Импорт завершен!\nУспешно: {success}\nОшибок: {errors}"
            if errors > 0:
                msg += "\n\nПодробности в логе."
            messagebox.showinfo("Импорт", msg)
            self._load_devices()
        except Exception as e:
            messagebox.showerror("Ошибка импорта", str(e))

    def _export_csv(self):
        """Экспорт текущих данных в CSV."""
        filepath = filedialog.asksaveasfilename(
            title="Сохранить как CSV",
            defaultextension=".csv",
            filetypes=[("CSV файлы", "*.csv")]
        )
        if not filepath:
            return
        
        devices = self.db.get_all_devices()
        DataExporter.to_csv(devices, filepath)
        messagebox.showinfo("Экспорт", f"Данные сохранены в {filepath}")

    def _export_markdown(self):
        """Экспорт текущих данных в Markdown."""
        filepath = filedialog.asksaveasfilename(
            title="Сохранить как Markdown",
            defaultextension=".md",
            filetypes=[("Markdown файлы", "*.md"), ("Все файлы", "*.*")]
        )
        if not filepath:
            return
        
        devices = self.db.get_all_devices()
        DataExporter.to_markdown(devices, filepath)
        messagebox.showinfo("Экспорт", f"Данные сохранены в {filepath}")


if __name__ == "__main__":
    app = Application()
    app.mainloop()
