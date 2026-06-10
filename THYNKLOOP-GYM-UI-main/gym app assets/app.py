import sys

from PyQt5.QtWidgets import QApplication, QMainWindow, QStackedWidget
from PyQt5.QtCore    import Qt, QTimer

from rfid_login import check_rfid_user, cleanup_rfid


class AppManager(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Thynkloop Gym")
        self.setStyleSheet("background-color: #001016;")

        self.stacked_widget = QStackedWidget()
        self.setCentralWidget(self.stacked_widget)

        self.pages    = {}
        self.user     = None
        self.last_uid = None

        self.load_initial_pages()
        self.show_page("home")

        # RFID global scanner
        self.rfid_timer = QTimer(self)
        self.rfid_timer.timeout.connect(self.check_global_rfid)
        self.rfid_timer.start(1000)

    # ── Initial page load ─────────────────────────────────────────────────────
    def load_initial_pages(self):
        from main import HomeScreen
        self.add_page("home", HomeScreen(self, user=self.user))

    # ── Page management ───────────────────────────────────────────────────────
    def add_page(self, page_name, page_widget):
        self.pages[page_name] = page_widget
        self.stacked_widget.addWidget(page_widget)
        print(f"[INFO] Page '{page_name}' added to stack")

    def show_page(self, page_name, **kwargs):
        if page_name not in self.pages:
            self.create_page(page_name, **kwargs)

        page = self.pages[page_name]

        if hasattr(page, "set_user"):
            page.set_user(self.user)

        if hasattr(page, "timer"):
            try:
                page.timer.start(1000)
            except Exception:
                pass

        self.stacked_widget.setCurrentWidget(page)
        print(f"[INFO] Switched to page: {page_name}")

    def create_page(self, page_name, **kwargs):
        if page_name == "home":
            from main import HomeScreen
            self.add_page("home", HomeScreen(self, user=self.user))

        elif page_name == "dashboard":
            from selection_mode import SelectionMode
            self.add_page(
                "dashboard",
                SelectionMode(
                    app_manager=self,
                    mode_name=kwargs.get("mode_name", "Standard"),
                    user=self.user,
                )
            )

        elif page_name == "training":
            from training_mode import TrainingMode
            self.add_page("training", TrainingMode(self, user=self.user))

        elif page_name == "selection":
            from selection_mode import SelectionMode
            self.add_page(
                "selection",
                SelectionMode(
                    app_manager=self,
                    mode_name=kwargs.get("mode_name", "Standard"),
                    user=self.user,
                )
            )

        elif page_name == "training_session":
            from standard_training import StandardTraining
            current_user = kwargs.get("user", self.user)
            self.add_page(
                "training_session",
                StandardTraining(
                    app_manager   = self,
                    user          = current_user,
                    mode_name     = kwargs.get("mode_name",     "Standard"),
                    weight        = kwargs.get("weight",        50),
                    time_duration = kwargs.get("time_duration", 40),
                    set_type      = kwargs.get("set_type",      "down"),
                    reps          = kwargs.get("reps",          8),
                    weight_range  = kwargs.get("weight_range",  5),
                    num_sets      = kwargs.get("num_sets",      3),
                )
            )

        elif page_name == "login":
            from login_screen import LoginScreen
            self.add_page("login", LoginScreen(self))

        elif page_name == "forgot_password":
            from login_screen import ForgotPasswordScreen
            self.add_page("forgot_password", ForgotPasswordScreen(self))

    def remove_page(self, page_name):
        if page_name not in self.pages:
            return

        page = self.pages[page_name]

        # Stop any timer the page may have
        for timer_name in [
            "timer", "training_timer", "clock_timer", "_clock_timer",
            "uart_timer", "feedback_timer", "_poll_timer",
        ]:
            if hasattr(page, timer_name):
                try:
                    t = getattr(page, timer_name)
                    if t.isActive():
                        t.stop()
                except Exception:
                    pass

        self.stacked_widget.removeWidget(page)
        page.setParent(None)
        page.deleteLater()
        del self.pages[page_name]

        print(f"[INFO] Page '{page_name}' removed")

    def refresh_all_pages_user(self):
        for page in self.pages.values():
            if hasattr(page, "set_user"):
                page.set_user(self.user)

    # ── idToken refresh ───────────────────────────────────────────────────────
    def _ensure_id_token(self):
        """
        QR sessions arrive without an idToken. Try to get one silently
        using a cached refresh_token. Falls back to "" so downstream
        writes fail gracefully instead of crashing.
        """
        if not self.user:
            return
        if self.user.get("idToken"):
            return

        try:
            from firebase_auth import re_auth_silent
            new_token = re_auth_silent(
                self.user.get("uid", ""),
                self.user.get("email", ""),
            )
            if new_token:
                self.user["idToken"] = new_token
                self.refresh_all_pages_user()
                print("[AppManager] idToken refreshed silently")
        except (ImportError, Exception):
            self.user.setdefault("idToken", "")

    # ── RFID ──────────────────────────────────────────────────────────────────
    def check_global_rfid(self):
        print("🔄 RFID timer running...")

        try:
            user = check_rfid_user()
            print("📡 RFID result:", user)

            if not user:
                return

            uid = str(user.get("uid", "")).strip()

            if uid and uid == self.last_uid:
                print("⚠ Same card ignored")
                return

            self.last_uid = uid
            self.user     = user

            print(f"✅ RFID user switched: {user.get('username') or user.get('name')}")

            self.refresh_all_pages_user()
            self.go_home()

        except Exception as e:
            print("❌ RFID CHECK ERROR:", e)

    # ── Login success (QR + manual) ───────────────────────────────────────────
    def on_login_success(self, user: dict):
        """
        Called after every successful login (QR scan OR manual form).
        Goes to Welcome (home) page first — user clicks START to reach
        the training selection screen.

        Flow: Login → Welcome Page → START → Standard Training Selection
        """
        self.user     = user
        self.last_uid = str(user.get("uid", "")).strip()

        print(f"[INFO] User logged in: {user.get('username') or user.get('name')}")

        self._ensure_id_token()
        self.refresh_all_pages_user()
        self.go_home()

    def logout(self):
        print(f"[INFO] Logging out "
              f"{self.user.get('username') if self.user else 'guest user'}")

        self.user     = None
        self.last_uid = None

        for page_name in list(self.pages.keys()):
            self.remove_page(page_name)

        self.show_page("home")

    # ── Navigation helpers ────────────────────────────────────────────────────
    def go_home(self):
        if "home" in self.pages:
            self.remove_page("home")
        self.show_page("home")

    def go_dashboard(self):
        """Post-login landing — SelectionMode (Standard by default)."""
        if "dashboard" in self.pages:
            self.remove_page("dashboard")
        self.show_page("dashboard", mode_name="Standard")

    def go_training(self):
        if "training" in self.pages:
            self.remove_page("training")
        self.show_page("training")

    def go_selection(self, mode_name="Standard"):
        """
        Called by SelectionMode tab buttons — rebuilds the page fresh
        each time so the correct mode_name is always used.
        """
        if "selection" in self.pages:
            self.remove_page("selection")
        self.show_page("selection", mode_name=mode_name)

    def go_login(self):
        if "login" in self.pages:
            self.remove_page("login")
        self.show_page("login")

    def go_history(self):
        """Placeholder — add your history page here when ready."""
        print("[INFO] go_history() called — page not yet implemented")

    def go_profile(self):
        """Placeholder — add your profile page here when ready."""
        print("[INFO] go_profile() called — page not yet implemented")

    def start_workout(
        self,
        mode_name,
        weight,
        time_duration,
        set_type,
        reps,
        weight_range,
        num_sets,
    ):
        if "training_session" in self.pages:
            self.remove_page("training_session")

        self.show_page(
            "training_session",
            mode_name     = mode_name,
            weight        = weight,
            time_duration = time_duration,
            set_type      = set_type,
            reps          = reps,
            weight_range  = weight_range,
            num_sets      = num_sets,
            user          = self.user,
        )

    # ── Key handling ──────────────────────────────────────────────────────────
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.showNormal()
        elif event.key() == Qt.Key_F11:
            if self.isFullScreen():
                self.showNormal()
            else:
                self.showFullScreen()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        try:
            cleanup_rfid()
        except Exception:
            pass
        event.accept()


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)

    manager = AppManager()
    manager.showFullScreen()

    sys.exit(app.exec_())