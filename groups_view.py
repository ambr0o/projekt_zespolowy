from datetime import date
from html import escape

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import database
from personal_view import format_date_pl, format_pln
from settlement import minimize_transfers
from theme import apply_card_shadow, get_safe_icon, theme_manager

NO_GROUP_SELECTED_TEXT = "Wybierz grupę z tabeli powyżej, aby zobaczyć jej rachunki i rozliczenie."


class AddGroupExpenseDialog(QDialog):
    """Okno dodawania wspólnego rachunku: kto zapłacił i na kogo dzielimy kwotę po równo."""

    def __init__(self, group_id: int, group_name: str, parent=None):
        super().__init__(parent)
        self.group_id = group_id

        self.setWindowTitle("Nowy rachunek w grupie")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(22, 22, 22, 22)

        header = QLabel(f"Nowy rachunek: {group_name}")
        header.setObjectName("PageTitle")
        header.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(header)

        form = QFormLayout()
        form.setSpacing(10)

        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText("np. 120.00")

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("np. Zakupy, Paliwo, Nocleg")

        today = date.today()
        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDate(QDate(today.year, today.month, today.day))
        self.date_input.setDisplayFormat("dd-MM-yyyy")

        members = database.get_group_members(group_id)

        self.payer_combo = QComboBox()
        for member_id, member_name in members:
            self.payer_combo.addItem(member_name, member_id)

        participants_box = QVBoxLayout()
        participants_box.setSpacing(6)
        self.participant_checkboxes: list[tuple[int, QCheckBox]] = []
        for member_id, member_name in members:
            checkbox = QCheckBox(member_name)
            checkbox.setChecked(True)
            participants_box.addWidget(checkbox)
            self.participant_checkboxes.append((member_id, checkbox))

        form.addRow("Kwota (zł):", self.amount_input)
        form.addRow("Opis:", self.title_input)
        form.addRow("Data:", self.date_input)
        form.addRow("Zapłacił(a):", self.payer_combo)
        form.addRow("Podziel na:", participants_box)
        layout.addLayout(form)

        split_hint = QLabel("Kwota zostanie podzielona po równo między zaznaczone osoby.")
        split_hint.setObjectName("MutedText")
        layout.addWidget(split_hint)

        buttons_row = QHBoxLayout()
        cancel_btn = QPushButton("Anuluj")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Zapisz")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.setIcon(get_safe_icon("fa5s.check", "#ffffff"))
        save_btn.clicked.connect(self.handle_save)

        buttons_row.addStretch()
        buttons_row.addWidget(cancel_btn)
        buttons_row.addWidget(save_btn)
        layout.addLayout(buttons_row)

    def handle_save(self) -> None:
        participant_ids = [
            member_id
            for member_id, checkbox in self.participant_checkboxes
            if checkbox.isChecked()
        ]
        try:
            database.add_group_expense(
                group_id=self.group_id,
                title=self.title_input.text(),
                amount_str=self.amount_input.text(),
                paid_by_member_id=self.payer_combo.currentData(),
                participant_ids=participant_ids,
                date_str=self.date_input.date().toString("yyyy-MM-dd"),
            )
        except ValueError as err:
            QMessageBox.warning(self, "Błąd danych", str(err))
            return

        self.accept()


class GroupsSplitWidget(QWidget):
    """Widok 2: Tworzenie grup i rozliczenia w stylu Splitwise."""

    def __init__(self):
        super().__init__()
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        header = QLabel("Rozliczenia grupowe")
        header.setObjectName("PageTitle")
        main_layout.addWidget(header)

        content_layout = QHBoxLayout()
        content_layout.setSpacing(16)

        # --- Lewa karta: Kreator nowej grupy ---
        create_card = QFrame()
        create_card.setObjectName("Card")
        create_card.setMaximumWidth(380)
        apply_card_shadow(create_card)

        create_layout = QVBoxLayout(create_card)
        create_layout.setContentsMargins(18, 18, 18, 18)
        create_layout.setSpacing(10)

        card_title = QLabel("Utwórz nową grupę (min. 2 osoby)")
        card_title.setObjectName("SectionTitle")
        create_layout.addWidget(card_title)

        create_layout.addWidget(QLabel("Nazwa grupy:"))
        self.group_name_input = QLineEdit()
        self.group_name_input.setPlaceholderText("np. Wyjazd w Bieszczady / Mieszkanie")
        create_layout.addWidget(self.group_name_input)

        create_layout.addSpacing(4)
        create_layout.addWidget(QLabel("Uczestnicy grupy:"))

        member_add_row = QHBoxLayout()
        self.member_name_input = QLineEdit()
        self.member_name_input.setPlaceholderText("Imię uczestnika (np. Ania)")
        self.member_name_input.returnPressed.connect(self.handle_add_member_to_draft)

        self.add_member_btn = QPushButton("Dodaj")
        self.add_member_btn.setIcon(get_safe_icon("fa5s.user-plus"))
        self.add_member_btn.clicked.connect(self.handle_add_member_to_draft)

        member_add_row.addWidget(self.member_name_input)
        member_add_row.addWidget(self.add_member_btn)
        create_layout.addLayout(member_add_row)

        self.draft_members_list = QListWidget()
        self.draft_members_list.setObjectName("MembersDraftList")
        self.draft_members_list.setMaximumHeight(170)
        create_layout.addWidget(self.draft_members_list)

        self.remove_member_btn = QPushButton("Usuń zaznaczoną osobę")
        self.remove_member_btn.clicked.connect(self.handle_remove_member_from_draft)
        create_layout.addWidget(self.remove_member_btn)

        create_layout.addSpacing(8)
        self.create_group_btn = QPushButton("Utwórz grupę")
        self.create_group_btn.setObjectName("PrimaryBtn")
        self.create_group_btn.setIcon(get_safe_icon("fa5s.check", "#ffffff"))
        self.create_group_btn.clicked.connect(self.handle_create_group)
        create_layout.addWidget(self.create_group_btn)

        create_layout.addStretch()
        content_layout.addWidget(create_card)

        # --- Prawa kolumna: Lista zapisanych grup i szczegóły ---
        right_layout = QVBoxLayout()
        right_layout.setSpacing(14)

        groups_card = QFrame()
        groups_card.setObjectName("Card")
        apply_card_shadow(groups_card)
        groups_list_layout = QVBoxLayout(groups_card)
        groups_list_layout.setContentsMargins(18, 18, 18, 18)
        groups_list_layout.setSpacing(10)

        groups_title = QLabel("Twoje grupy")
        groups_title.setObjectName("SectionTitle")
        groups_list_layout.addWidget(groups_title)

        self.groups_table = QTableWidget()
        self.groups_table.setColumnCount(4)
        self.groups_table.setHorizontalHeaderLabels(
            ["ID", "Nazwa grupy", "Liczba osób", "Uczestnicy"]
        )
        self.groups_table.setColumnHidden(0, True)
        self.groups_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.groups_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.groups_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.groups_table.itemSelectionChanged.connect(self.handle_group_selected)
        self.groups_table.setMinimumHeight(130)
        groups_list_layout.addWidget(self.groups_table)

        groups_actions_row = QHBoxLayout()
        self.delete_group_btn = QPushButton("Usuń zaznaczoną grupę")
        self.delete_group_btn.setObjectName("DangerBtn")
        self.delete_group_btn.setIcon(get_safe_icon("fa5s.trash-alt", "#dc2626"))
        self.delete_group_btn.clicked.connect(self.handle_delete_group)
        groups_actions_row.addWidget(self.delete_group_btn)
        groups_actions_row.addStretch()
        groups_list_layout.addLayout(groups_actions_row)

        right_layout.addWidget(groups_card)

        details_card = QFrame()
        details_card.setObjectName("Card")
        apply_card_shadow(details_card)
        details_layout = QVBoxLayout(details_card)
        details_layout.setContentsMargins(18, 16, 18, 16)
        details_layout.setSpacing(6)

        details_header_row = QHBoxLayout()
        details_title = QLabel("Szczegóły i rozliczenia wybranej grupy")
        details_title.setObjectName("SectionTitle")
        details_header_row.addWidget(details_title)
        details_header_row.addStretch()

        self.add_expense_btn = QPushButton("Dodaj rachunek")
        self.add_expense_btn.setObjectName("PrimaryBtn")
        self.add_expense_btn.setIcon(get_safe_icon("fa5s.plus", "#ffffff"))
        self.add_expense_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_expense_btn.clicked.connect(self.handle_add_expense)
        details_header_row.addWidget(self.add_expense_btn)
        details_layout.addLayout(details_header_row)

        self.selected_group_label = QLabel(NO_GROUP_SELECTED_TEXT)
        self.selected_group_label.setWordWrap(True)
        details_layout.addWidget(self.selected_group_label)

        self.expenses_table = QTableWidget()
        self.expenses_table.setColumnCount(6)
        self.expenses_table.setHorizontalHeaderLabels(
            ["ID", "Data", "Opis", "Kwota", "Zapłacił(a)", "Podział"]
        )
        self.expenses_table.setColumnHidden(0, True)
        self.expenses_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.expenses_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.expenses_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.expenses_table.verticalHeader().setVisible(False)
        expenses_header = self.expenses_table.horizontalHeader()
        expenses_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        expenses_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        details_layout.addWidget(self.expenses_table, stretch=1)

        expenses_actions_row = QHBoxLayout()
        self.delete_expense_btn = QPushButton("Usuń zaznaczony rachunek")
        self.delete_expense_btn.setObjectName("DangerBtn")
        self.delete_expense_btn.setIcon(get_safe_icon("fa5s.trash-alt", "#dc2626"))
        self.delete_expense_btn.clicked.connect(self.handle_delete_expense)
        expenses_actions_row.addWidget(self.delete_expense_btn)
        expenses_actions_row.addStretch()
        details_layout.addLayout(expenses_actions_row)

        settlement_row = QHBoxLayout()
        settlement_row.setSpacing(24)

        balances_box = QVBoxLayout()
        balances_box.setSpacing(4)
        balances_title = QLabel("Bilans osób")
        balances_title.setObjectName("SectionTitle")
        self.balances_label = QLabel()
        self.balances_label.setTextFormat(Qt.TextFormat.RichText)
        self.balances_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        balances_box.addWidget(balances_title)
        balances_box.addWidget(self.balances_label)
        balances_box.addStretch()

        transfers_box = QVBoxLayout()
        transfers_box.setSpacing(4)
        transfers_title = QLabel("Kto komu oddaje")
        transfers_title.setObjectName("SectionTitle")
        self.transfers_label = QLabel()
        self.transfers_label.setTextFormat(Qt.TextFormat.RichText)
        self.transfers_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.transfers_label.setWordWrap(True)
        transfers_box.addWidget(transfers_title)
        transfers_box.addWidget(self.transfers_label)
        transfers_box.addStretch()

        settlement_row.addLayout(balances_box, stretch=1)
        settlement_row.addLayout(transfers_box, stretch=1)
        details_layout.addLayout(settlement_row)

        right_layout.addWidget(details_card, stretch=1)
        content_layout.addLayout(right_layout, stretch=1)

        main_layout.addLayout(content_layout)

        self.selected_group_id: int | None = None
        self.selected_group_name = ""

        theme_manager.theme_changed.connect(self.on_theme_changed)
        self.refresh_groups_table()

    def on_theme_changed(self, _mode: str) -> None:
        self.add_member_btn.setIcon(get_safe_icon("fa5s.user-plus"))
        danger_color = theme_manager.get_colors()["DANGER_TEXT"]
        self.delete_group_btn.setIcon(get_safe_icon("fa5s.trash-alt", danger_color))
        self.delete_expense_btn.setIcon(get_safe_icon("fa5s.trash-alt", danger_color))
        self.refresh_group_details()

    def handle_add_member_to_draft(self) -> None:
        name = self.member_name_input.text().strip()
        if not name:
            return

        existing = [
            self.draft_members_list.item(i).text().lower()
            for i in range(self.draft_members_list.count())
        ]
        if name.lower() in existing:
            QMessageBox.information(
                self, "Duplikat", f"Osoba '{name}' jest już na liście uczestników."
            )
            return

        self.draft_members_list.addItem(name)
        self.member_name_input.clear()
        self.member_name_input.setFocus()

    def handle_remove_member_from_draft(self) -> None:
        row = self.draft_members_list.currentRow()
        if row >= 0:
            self.draft_members_list.takeItem(row)

    def handle_create_group(self) -> None:
        group_name = self.group_name_input.text()
        members = [
            self.draft_members_list.item(i).text()
            for i in range(self.draft_members_list.count())
        ]

        try:
            database.create_group(group_name, members)
        except ValueError as err:
            QMessageBox.warning(self, "Błąd tworzenia grupy", str(err))
            return

        self.group_name_input.clear()
        self.member_name_input.clear()
        self.draft_members_list.clear()
        self.refresh_groups_table()

    def handle_delete_group(self) -> None:
        selected_rows = self.groups_table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.information(self, "Informacja", "Zaznacz grupę do usunięcia.")
            return

        row_index = selected_rows[0].row()
        group_id = int(self.groups_table.item(row_index, 0).text())
        group_name = self.groups_table.item(row_index, 1).text()

        reply = QMessageBox.question(
            self,
            "Potwierdzenie",
            f"Czy na pewno usunąć grupę '{group_name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            database.delete_group(group_id)
            self.refresh_groups_table()

    def handle_group_selected(self) -> None:
        selected_rows = self.groups_table.selectionModel().selectedRows()
        if not selected_rows:
            return

        row_index = selected_rows[0].row()
        self.selected_group_id = int(self.groups_table.item(row_index, 0).text())
        self.selected_group_name = self.groups_table.item(row_index, 1).text()
        self.refresh_group_details()

    def refresh_groups_table(self) -> None:
        groups = database.get_all_groups()
        self.groups_table.setRowCount(len(groups))

        selected_row: int | None = None
        for row_idx, (g_id, g_name, _created_at, members) in enumerate(groups):
            self.groups_table.setItem(row_idx, 0, QTableWidgetItem(str(g_id)))
            self.groups_table.setItem(row_idx, 1, QTableWidgetItem(g_name))
            count_item = QTableWidgetItem(str(len(members)))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.groups_table.setItem(row_idx, 2, count_item)
            self.groups_table.setItem(row_idx, 3, QTableWidgetItem(", ".join(members)))
            if g_id == self.selected_group_id:
                selected_row = row_idx

        # Po odświeżeniu wiersze mogą się przesunąć, więc zaznaczamy grupę po jej ID.
        if selected_row is not None:
            self.groups_table.selectRow(selected_row)
            self.groups_table.scrollToItem(self.groups_table.item(selected_row, 1))
        else:
            self.groups_table.clearSelection()
            self.selected_group_id = None
            self.selected_group_name = ""
            self.refresh_group_details()

    # =========================================================
    # WSPÓLNE RACHUNKI I ROZLICZENIE WYBRANEJ GRUPY
    # =========================================================

    def refresh_group_details(self) -> None:
        has_group = self.selected_group_id is not None
        self.add_expense_btn.setEnabled(has_group)
        self.delete_expense_btn.setEnabled(has_group)

        if self.selected_group_id is None:
            self.selected_group_label.setText(NO_GROUP_SELECTED_TEXT)
            self.expenses_table.setRowCount(0)
            self.balances_label.setText(self._muted_html("Brak wybranej grupy."))
            self.transfers_label.setText(self._muted_html("Brak wybranej grupy."))
            return

        members = database.get_group_members(self.selected_group_id)
        expenses = database.get_group_expenses(self.selected_group_id)
        balances = database.get_group_balances(self.selected_group_id)

        member_names = ", ".join(escape(name) for _member_id, name in members)
        self.selected_group_label.setText(
            f"Aktywna grupa: <b>{escape(self.selected_group_name)}</b>"
            f"<br>Uczestnicy: {member_names}"
        )

        self.expenses_table.setRowCount(len(expenses))
        for row_idx, (e_id, date_str, title, amount_grosze, payer, count) in enumerate(
            expenses
        ):
            split_text = "wszyscy" if count == len(members) else f"{count} z {len(members)} os."
            self.expenses_table.setItem(row_idx, 0, QTableWidgetItem(str(e_id)))
            self.expenses_table.setItem(row_idx, 1, QTableWidgetItem(format_date_pl(date_str)))
            self.expenses_table.setItem(row_idx, 2, QTableWidgetItem(title))
            self.expenses_table.setItem(row_idx, 3, QTableWidgetItem(format_pln(amount_grosze)))
            self.expenses_table.setItem(row_idx, 4, QTableWidgetItem(payer))
            self.expenses_table.setItem(row_idx, 5, QTableWidgetItem(split_text))

        if not expenses:
            hint = "Dodaj pierwszy rachunek, aby zobaczyć rozliczenie."
            self.balances_label.setText(self._muted_html(hint))
            self.transfers_label.setText(self._muted_html(hint))
            return

        balance_lines = [
            f"{escape(name)}: {self._balance_html(balance)}" for _id, name, balance in balances
        ]
        self.balances_label.setText("<br>".join(balance_lines))

        names_by_id = {member_id: name for member_id, name, _balance in balances}
        transfers = minimize_transfers(
            {member_id: balance for member_id, _name, balance in balances}
        )
        if not transfers:
            self.transfers_label.setText(self._muted_html("Wszyscy są rozliczeni."))
            return

        transfer_lines = [
            f"{escape(names_by_id[debtor])} → {escape(names_by_id[creditor])}: "
            f"<b>{format_pln(amount)}</b>"
            for debtor, creditor, amount in transfers
        ]
        self.transfers_label.setText("<br>".join(transfer_lines))

    def _balance_html(self, balance_grosze: int) -> str:
        if balance_grosze > 0:
            color = "#10b981"
        elif balance_grosze < 0:
            color = "#ef4444"
        else:
            color = theme_manager.get_colors()["TEXT_MUTED"]
        amount_text = format_pln(balance_grosze, show_plus=True)
        return f'<span style="color: {color}; font-weight: bold;">{amount_text}</span>'

    def _muted_html(self, text: str) -> str:
        color = theme_manager.get_colors()["TEXT_MUTED"]
        return f'<span style="color: {color};">{escape(text)}</span>'

    def handle_add_expense(self) -> None:
        if self.selected_group_id is None:
            QMessageBox.information(self, "Informacja", "Najpierw wybierz grupę z tabeli.")
            return

        dialog = AddGroupExpenseDialog(self.selected_group_id, self.selected_group_name, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh_group_details()

    def handle_delete_expense(self) -> None:
        selected_rows = self.expenses_table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.information(self, "Informacja", "Zaznacz rachunek do usunięcia.")
            return

        row_index = selected_rows[0].row()
        expense_id = int(self.expenses_table.item(row_index, 0).text())
        expense_title = self.expenses_table.item(row_index, 2).text()

        reply = QMessageBox.question(
            self,
            "Potwierdzenie",
            f"Czy na pewno usunąć rachunek '{expense_title}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            database.delete_group_expense(expense_id)
            self.refresh_group_details()