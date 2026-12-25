"""Tabla editable con los puntos de una curva de empuje."""

import tkinter as tk
from tkinter import ttk

COLUMNS = (("time", "Tiempo (s)"), ("thrust", "Empuje (N)"))
VISIBLE_ROWS = 4


class CurveTable:
    """Tabla de dos columnas que se edita celda a celda.

    Los cambios se aplican mientras se escriben. Al ser editable termina siempre
    en una fila vacía, donde se añaden los puntos nuevos.

    Attributes:
        frame: Contenedor de Tkinter, para colocarlo en la ventana.
        tree: Lista que muestra los puntos.
        text: Texto de la celda en edición.
    """

    def __init__(self, parent, on_change):
        """Crea la tabla vacía y editable.

        Args:
            parent: Contenedor de Tkinter.
            on_change: Función sin argumentos que se llama tras cada edición.
        """
        self.on_change = on_change
        self.is_editable = True
        # Celda en edición, `(fila, columna)`, y su texto anterior.
        self.cell = None
        self.original = ""
        self.frame = ttk.Frame(parent, style="Card.TFrame")
        self.frame.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            self.frame, columns=[name for name, _ in COLUMNS], show="headings",
            height=VISIBLE_ROWS, selectmode="browse",
        )
        for name, title in COLUMNS:
            self.tree.heading(name, text=title)
            self.tree.column(name, width=100, anchor="e")
        self.tree.grid(row=0, column=0, sticky="ew")
        self.scrollbar = ttk.Scrollbar(self.frame, command=self.tree.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.scroll)
        self.text = tk.StringVar(self.frame)
        self.editor = ttk.Entry(self.tree, textvariable=self.text, justify="right")
        self.text.trace_add("write", self.write_cell)
        self.tree.bind("<ButtonRelease-1>", self.click)
        for key in ("<Return>", "<KP_Enter>", "<Tab>"):
            self.editor.bind(key, self.edit_next)
        self.editor.bind("<Escape>", self.cancel)
        self.editor.bind("<FocusOut>", lambda _event: self.close())
        self.set_rows(())

    def get_rows(self):
        """Devuelve los textos `(tiempo, empuje)` de cada fila, también las vacías."""
        return [
            tuple(self.tree.set(item, name) for name, _ in COLUMNS)
            for item in self.tree.get_children()
        ]

    def set_rows(self, rows, is_editable=True):
        """Sustituye todos los puntos, sin llamar a `on_change`.

        Args:
            rows: Textos `(tiempo, empuje)` de cada fila.
            is_editable: Si se pueden modificar las celdas.
        """
        self.close()
        self.is_editable = is_editable
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", values=row)
        self.add_blank_row()

    def add_blank_row(self):
        """Añade una fila vacía al final si la tabla es editable y no la tiene."""
        rows = self.get_rows()
        if self.is_editable and (not rows or any(text.strip() for text in rows[-1])):
            self.tree.insert("", "end", values=("", ""))

    def delete_row(self):
        """Elimina la fila seleccionada."""
        selected = self.tree.selection()
        if not self.is_editable or not selected:
            return
        self.close()
        self.tree.delete(*selected)
        self.add_blank_row()
        self.on_change()

    def click(self, event):
        """Edita la celda pulsada.

        Args:
            event: Evento del mouse sobre la tabla.
        """
        item = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)
        if item and column:
            self.edit(item, COLUMNS[int(column[1:]) - 1][0])

    def edit(self, item, column):
        """Abre el editor sobre una celda, si la tabla es editable.

        Args:
            item: Identificador de la fila.
            column: Nombre de la columna: `time` o `thrust`.
        """
        self.close()
        if not self.is_editable:
            return
        self.original = self.tree.set(item, column)
        self.text.set(self.original)
        self.cell = item, column
        self.tree.see(item)
        self.tree.selection_set(item)
        self.place_editor()
        self.editor.focus_set()
        self.editor.selection_range(0, "end")
        self.editor.icursor("end")

    def edit_next(self, _event=None):
        """Pasa del tiempo al empuje, o del empuje a la fila siguiente.

        Args:
            _event: Evento de teclado. No se usa.

        Returns:
            `break`, para que Enter no simule ni Tab salga de la tabla.
        """
        if self.cell:
            item, column = self.cell
            if column == "time":
                self.edit(item, "thrust")
            elif following := self.tree.next(item):
                self.edit(following, "time")
            else:
                self.close()
        return "break"

    def cancel(self, _event=None):
        """Recupera el texto anterior de la celda y cierra el editor.

        Args:
            _event: Evento de teclado. No se usa.
        """
        self.text.set(self.original)
        self.close()

    def close(self):
        """Cierra el editor. Los cambios ya están aplicados."""
        self.cell = None
        self.editor.place_forget()

    def write_cell(self, *_args):
        """Copia a la tabla el texto que se escribe.

        Args:
            *_args: Datos del evento de Tkinter. No se usan.
        """
        if self.cell is None or self.tree.set(*self.cell) == self.text.get():
            return
        self.tree.set(*self.cell, self.text.get())
        self.add_blank_row()
        self.on_change()

    def scroll(self, first, last):
        """Actualiza la barra y mantiene el editor sobre su celda.

        Args:
            first: Fracción de la tabla donde empieza la parte visible.
            last: Fracción donde termina.
        """
        self.scrollbar.set(first, last)
        self.place_editor()

    def place_editor(self):
        """Sitúa el editor sobre su celda, o lo oculta si no está a la vista."""
        box = self.tree.bbox(*self.cell) if self.cell else ""
        if box:
            x, y, width, height = box
            self.editor.place(x=x, y=y, width=width, height=height)
        elif self.cell:
            self.editor.place_forget()
